"""
SynthGuard Audio Spectrogram & Visualization Module
=====================================================
Generates:
  1. Mel spectrogram image
  2. Waveform plot
  3. Suspicious time region highlight
Uses: librosa (ISC License), matplotlib (PSF License)
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ml-common'))

import numpy as np
import librosa
import librosa.display
import matplotlib
matplotlib.use("Agg")  # Non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


def generate_mel_spectrogram(
    audio_path: str,
    output_path: str,
    suspicious_regions: list = None,
    title: str = "Mel Spectrogram — SynthGuard Analysis"
) -> str:
    """
    Generate Mel spectrogram image with optional suspicious region highlights.

    Args:
        audio_path: Path to audio file (WAV)
        output_path: Path to save PNG image
        suspicious_regions: list of (start_sec, end_sec) tuples to highlight
        title: Chart title

    Returns:
        Path to saved image
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    try:
        y, sr = librosa.load(str(audio_path), sr=16000, mono=True)
    except Exception as e:
        logger.error(f"Failed to load audio for spectrogram: {e}")
        return _generate_error_image(output_path, str(e))

    # Clip to 60s for visualization
    max_samples = sr * 60
    if len(y) > max_samples:
        y = y[:max_samples]

    # ── Generate Mel spectrogram ───────────────────────────────────────────
    n_fft = 2048
    hop_length = 512
    n_mels = 128

    mel_spec = librosa.feature.melspectrogram(
        y=y, sr=sr, n_fft=n_fft, hop_length=hop_length, n_mels=n_mels, fmax=8000
    )
    mel_db = librosa.power_to_db(mel_spec, ref=np.max)

    fig, axes = plt.subplots(2, 1, figsize=(12, 8), facecolor="#0d1117")
    fig.patch.set_facecolor("#0d1117")

    # ── Mel Spectrogram ───────────────────────────────────────────────────
    ax1 = axes[0]
    ax1.set_facecolor("#161b22")
    img = librosa.display.specshow(
        mel_db, sr=sr, hop_length=hop_length,
        x_axis="time", y_axis="mel", fmax=8000,
        ax=ax1, cmap="magma"
    )
    ax1.set_title(title, color="#c9d1d9", fontsize=13, fontweight="bold", pad=10)
    ax1.set_xlabel("Time (s)", color="#8b949e")
    ax1.set_ylabel("Frequency (Hz)", color="#8b949e")
    ax1.tick_params(colors="#8b949e")
    for spine in ax1.spines.values():
        spine.set_edgecolor("#30363d")

    # Highlight suspicious regions
    if suspicious_regions:
        duration = len(y) / sr
        for (start, end) in suspicious_regions:
            if start < duration:
                end = min(end, duration)
                rect = patches.Rectangle(
                    (start, ax1.get_ylim()[0]),
                    end - start,
                    ax1.get_ylim()[1] - ax1.get_ylim()[0],
                    linewidth=2, edgecolor="#ff4444",
                    facecolor="#ff444433", label="Suspicious Region"
                )
                ax1.add_patch(rect)
        ax1.legend(loc="upper right", facecolor="#161b22",
                   labelcolor="#ff4444", framealpha=0.8)

    plt.colorbar(img, ax=ax1, format="%+2.0f dB").ax.tick_params(colors="#8b949e")

    # ── Waveform ──────────────────────────────────────────────────────────
    ax2 = axes[1]
    ax2.set_facecolor("#161b22")
    times = np.linspace(0, len(y) / sr, len(y))
    ax2.plot(times, y, color="#7c3aed", linewidth=0.6, alpha=0.8)
    ax2.axhline(0, color="#30363d", linewidth=0.5)
    ax2.set_title("Waveform", color="#c9d1d9", fontsize=11, pad=6)
    ax2.set_xlabel("Time (s)", color="#8b949e")
    ax2.set_ylabel("Amplitude", color="#8b949e")
    ax2.tick_params(colors="#8b949e")
    ax2.set_xlim(0, len(y) / sr)
    for spine in ax2.spines.values():
        spine.set_edgecolor("#30363d")

    # RMS energy envelope
    frame_length = 2048
    hop = 512
    rms = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop)[0]
    rms_times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop)
    ax2.fill_between(rms_times, -rms, rms, color="#a855f7", alpha=0.3, label="RMS Energy")
    ax2.legend(loc="upper right", facecolor="#161b22",
               labelcolor="#a855f7", framealpha=0.8)

    # Suspicious region highlights on waveform
    if suspicious_regions:
        for (start, end) in suspicious_regions:
            ax2.axvspan(start, min(end, len(y)/sr), alpha=0.2, color="#ef4444")

    plt.tight_layout(pad=2.0)
    plt.savefig(str(output_path), dpi=120, bbox_inches="tight",
                facecolor="#0d1117", edgecolor="none")
    plt.close(fig)
    logger.info(f"✅ Spectrogram saved: {output_path}")
    return str(output_path)


def generate_waveform_only(audio_path: str, output_path: str) -> str:
    """Generate a standalone waveform image."""
    try:
        y, sr = librosa.load(str(audio_path), sr=16000, mono=True)
    except Exception as e:
        return _generate_error_image(output_path, str(e))

    fig, ax = plt.subplots(figsize=(10, 3), facecolor="#0d1117")
    ax.set_facecolor("#161b22")
    times = np.linspace(0, len(y) / sr, len(y))
    ax.plot(times, y, color="#7c3aed", linewidth=0.5)
    ax.set_xlabel("Time (s)", color="#8b949e")
    ax.set_ylabel("Amplitude", color="#8b949e")
    ax.tick_params(colors="#8b949e")
    for spine in ax.spines.values():
        spine.set_edgecolor("#30363d")
    plt.tight_layout()
    plt.savefig(str(output_path), dpi=100, bbox_inches="tight",
                facecolor="#0d1117", edgecolor="none")
    plt.close(fig)
    return str(output_path)


def _generate_error_image(output_path: str, error_msg: str) -> str:
    """Generate placeholder error image."""
    fig, ax = plt.subplots(figsize=(8, 4), facecolor="#0d1117")
    ax.set_facecolor("#161b22")
    ax.text(0.5, 0.5, f"Spectrogram unavailable\n{error_msg[:80]}",
            ha="center", va="center", color="#ef4444",
            fontsize=10, transform=ax.transAxes, wrap=True)
    ax.axis("off")
    plt.savefig(str(output_path), dpi=100, bbox_inches="tight",
                facecolor="#0d1117", edgecolor="none")
    plt.close(fig)
    return str(output_path)


def detect_suspicious_audio_regions(audio_path: str, threshold_db: float = -20.0) -> list:
    """
    Detect suspicious silent/abnormal regions in audio.
    Returns list of (start_sec, end_sec) tuples.
    """
    try:
        y, sr = librosa.load(str(audio_path), sr=16000, mono=True)
    except Exception:
        return []

    hop = 512
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rms_db = librosa.amplitude_to_db(rms, ref=np.max)

    suspicious = []
    in_region = False
    start_frame = 0

    for i, db in enumerate(rms_db):
        if db < threshold_db and not in_region:
            in_region = True
            start_frame = i
        elif db >= threshold_db and in_region:
            in_region = False
            start_sec = librosa.frames_to_time(start_frame, sr=sr, hop_length=hop)
            end_sec = librosa.frames_to_time(i, sr=sr, hop_length=hop)
            if end_sec - start_sec > 0.1:  # ignore very short gaps
                suspicious.append((float(start_sec), float(end_sec)))

    return suspicious
