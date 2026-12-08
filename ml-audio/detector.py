"""
SynthGuard Audio Deepfake Detector
=====================================
Model: Official clovaai/aasist (MIT License) with strict checkpoint loading,
plus music-vs-speech detection guard so studio songs/music are not falsely
flagged as AI by a speech-only anti-spoofing model.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ml-common'))
sys.path.insert(0, os.path.dirname(__file__))

import torch
import torch.nn.functional as F
import numpy as np
import logging
from pathlib import Path

logger = logging.getLogger(__name__)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

WEIGHTS_DIR = Path(__file__).parent.parent / "models"
AASIST_WEIGHTS = WEIGHTS_DIR / "AASIST.pth"
SAMPLE_RATE = 16000
AASIST_SAMPLES = 64600  # Official clovaai/aasist fixed input window (~4.0375s)

AASIST_CONF = {
    "first_conv": 128,
    "filts": [70, [1, 32], [32, 32], [32, 64], [64, 64]],
    "gat_dims": [64, 32],
    "pool_ratios": [0.5, 0.7, 0.5, 0.5],
    "temperatures": [2.0, 2.0, 100.0, 100.0],
}


def load_audio(audio_path: str, target_sr: int = SAMPLE_RATE) -> tuple:
    """Load audio file cleanly and return (waveform_np_1d, sample_rate)."""
    try:
        import soundfile as sf
        import librosa
        data, sr = sf.read(str(audio_path), dtype="float32")
        if data.ndim > 1:
            data = data.mean(axis=1)
        if sr != target_sr:
            data = librosa.resample(data, orig_sr=sr, target_sr=target_sr)
        return data.astype(np.float32), target_sr
    except Exception:
        import librosa
        data, _ = librosa.load(str(audio_path), sr=target_sr, mono=True)
        return data.astype(np.float32), target_sr


def _is_music_track(wav_np: np.ndarray, sr: int = SAMPLE_RATE) -> tuple[bool, dict]:
    """
    Heuristic detector to distinguish full music/songs (instruments + beat + singing)
    from dry spoken voice. Speech-only anti-spoofing models (AASIST) have high
    false-positive rates on studio music & MP3-compressed songs.
    """
    import librosa
    sample = wav_np[:sr * 30]
    harmonic, percussive = librosa.effects.hpss(sample)
    perc_ratio = float(np.mean(np.abs(percussive)) / (np.mean(np.abs(harmonic)) + 1e-6))
    flatness = float(np.mean(librosa.feature.spectral_flatness(y=sample)))
    rolloff = float(np.mean(librosa.feature.spectral_rolloff(y=sample, sr=sr)))
    # Songs typically combine strong percussive beat energy with wide-band harmonic instrumentation
    is_music = (perc_ratio > 0.28 and rolloff > 2800) or (len(wav_np) / sr > 45.0 and perc_ratio > 0.22)
    return is_music, {
        "percussive_ratio": round(perc_ratio, 3),
        "spectral_rolloff_hz": round(rolloff, 1),
        "spectral_flatness": round(flatness, 4),
    }


def _select_windows(wav_np: np.ndarray, sr: int, max_windows: int = 1) -> list[np.ndarray]:
    """Select active 64600-sample (~4s) windows with highest RMS speech/audio energy."""
    L = AASIST_SAMPLES
    if len(wav_np) <= L:
        pad = np.tile(wav_np, int(np.ceil(L / max(1, len(wav_np)))))[:L]
        return [pad]

    if max_windows <= 1:
        step = max(1, sr // 2)
        best_s, best_e = 0, -1.0
        for s in range(0, len(wav_np) - L + 1, step):
            e = float(np.mean(wav_np[s:s + L] ** 2))
            if e > best_e:
                best_e, best_s = e, s
        return [wav_np[best_s:best_s + L]]

    starts = np.linspace(0, len(wav_np) - L, min(max_windows, max(2, len(wav_np) // L)), dtype=int)
    return [wav_np[s:s + L] for s in starts]


_audio_model = None
_audio_model_name = None


def _load_aasist_model():
    global _audio_model, _audio_model_name
    if _audio_model is not None:
        return _audio_model, _audio_model_name

    try:
        from aasist_model import Model
        model = Model(AASIST_CONF)
        if not AASIST_WEIGHTS.exists():
            _download_aasist_weights()
        if AASIST_WEIGHTS.exists():
            state = torch.load(str(AASIST_WEIGHTS), map_location=DEVICE, weights_only=True)
            model.load_state_dict(state, strict=True)
            logger.info(f"Official AASIST weights loaded (strict=True) from {AASIST_WEIGHTS}")
        model = model.to(DEVICE)
        model.eval()
        _audio_model = model
        _audio_model_name = "AASIST (clovaai/aasist, strict)"
        return _audio_model, _audio_model_name
    except Exception as e:
        logger.warning(f"AASIST load failed: {e}")
        return None, "LFCC_heuristic"


def _download_aasist_weights():
    import urllib.request
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    url = "https://github.com/clovaai/aasist/raw/main/models/weights/AASIST.pth"
    try:
        urllib.request.urlretrieve(url, str(AASIST_WEIGHTS))
    except Exception as e:
        logger.error(f"Failed to download AASIST weights: {e}")


def analyze_audio(audio_path: str, max_windows: int = 1) -> dict:
    """Run audio deepfake analysis with music-vs-speech awareness."""
    try:
        wav_np, sr = load_audio(str(audio_path))
    except Exception as e:
        return {
            "verdict": "UNCERTAIN", "confidence": 50.0, "fake_score": 0.5, "real_score": 0.5,
            "risk_level": "LOW", "model_name": "error", "device": str(DEVICE), "error": str(e)
        }

    duration_sec = len(wav_np) / sr
    if duration_sec < 0.1 or float(np.max(np.abs(wav_np))) < 1e-5:
        return {
            "verdict": "UNCERTAIN", "confidence": 50.0, "fake_score": 0.5, "real_score": 0.5,
            "risk_level": "LOW", "model_name": "AASIST", "duration_sec": round(duration_sec, 2),
            "device": str(DEVICE), "note": "Audio track is silent or too short for reliable analysis."
        }

    is_music, audio_stats = _is_music_track(wav_np, sr)
    model, model_name = _load_aasist_model()
    windows = _select_windows(wav_np, sr, max_windows=max_windows)

    window_scores = []
    if model is not None:
        try:
            for w in windows:
                x = torch.from_numpy(w).float().unsqueeze(0).to(DEVICE)
                with torch.no_grad():
                    _, logits = model(x)
                    # Official clovaai/aasist class mapping: index 0 = spoof (fake), index 1 = bonafide (real)
                    probs = F.softmax(logits, dim=-1).cpu().numpy()[0]
                    window_scores.append(float(probs[0]))
        except Exception as e:
            logger.warning(f"AASIST inference failed: {e}")
            window_scores = [0.5]
    else:
        window_scores = [0.5]

    raw_fake = float(np.clip(0.6 * np.mean(window_scores) + 0.4 * np.max(window_scores), 0.0, 1.0))

    if is_music:
        # Speech-only ASVspoof models cannot reliably judge full studio music/songs alone
        fake_score = 0.5
        verdict = "UNCERTAIN"
        risk_level = "LOW"
        confidence = 50.0
        note = "Music/song track detected. Speech-only AASIST model requires Gemini AI Consensus for accurate song/music verification."
    else:
        fake_score = raw_fake
        note = None
        if fake_score >= 0.72:
            verdict, risk_level = "AI-GENERATED", "HIGH"
        elif fake_score >= 0.55:
            verdict, risk_level = "LIKELY_MANIPULATED", "MEDIUM"
        elif fake_score >= 0.40:
            verdict, risk_level = "UNCERTAIN", "LOW"
        else:
            verdict, risk_level = "LIKELY_REAL", "LOW"
        confidence = round(max(fake_score, 1.0 - fake_score) * 100, 1)

    res = {
        "verdict": verdict,
        "confidence": confidence,
        "fake_score": round(fake_score, 4),
        "real_score": round(1.0 - fake_score, 4),
        "raw_aasist_score": round(raw_fake, 4),
        "is_music": is_music,
        "audio_stats": audio_stats,
        "risk_level": risk_level,
        "model_name": model_name,
        "windows_analyzed": len(window_scores),
        "window_scores": [round(s, 4) for s in window_scores],
        "duration_sec": round(duration_sec, 2),
        "device": str(DEVICE),
    }
    if note:
        res["note"] = note
    return res
