"""
SynthGuard Audio Inference Test
=================================
Tests the complete audio pipeline on a real sample.
Run: python test_inference.py
"""
import sys, os, json
from pathlib import Path

BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE / "ml-audio"))
sys.path.insert(0, str(BASE / "ml-common"))

from dotenv import load_dotenv
load_dotenv(str(BASE / ".env"))
from ffmpeg_utils import FFMPEG_PATH
os.environ["FFMPEG_PATH"] = FFMPEG_PATH

import torch
print(f"\n{'='*60}")
print("SynthGuard — Audio Inference Test")
print(f"{'='*60}")
print(f"Device: {'CUDA (' + torch.cuda.get_device_name(0) + ')' if torch.cuda.is_available() else 'CPU'}")

# ── Step 1: Get/generate test audio ────────────────────────────────────────────
DEMO_DIR = BASE / "demo"
DEMO_DIR.mkdir(exist_ok=True)
WAV_FILE = DEMO_DIR / "test_audio.wav"

if not WAV_FILE.exists():
    print("\n[1/4] Generating test audio with ffmpeg (440Hz sine wave)...")
    import subprocess
    cmd = [FFMPEG_PATH, "-y", "-f", "lavfi",
           "-i", "sine=frequency=440:duration=10:sample_rate=16000",
           "-ac", "1", str(WAV_FILE)]
    result = subprocess.run(cmd, capture_output=True, timeout=30)
    if result.returncode == 0:
        print(f"  ✅ Generated: {WAV_FILE}")
    else:
        # Try extracting from test video if it exists
        test_video = DEMO_DIR / "test_video.mp4"
        if test_video.exists():
            from ffmpeg_utils import extract_audio
            extract_audio(str(test_video), str(WAV_FILE))
            print(f"  ✅ Extracted from video: {WAV_FILE}")
        else:
            print(f"  ❌ Cannot create test audio: {result.stderr.decode()}")
            sys.exit(1)
else:
    print(f"\n[1/4] Using existing test audio: {WAV_FILE}")

# ── Step 2: Download AASIST weights ────────────────────────────────────────────
print("\n[2/4] Checking AASIST weights...")
MODELS_DIR = BASE / "models"
MODELS_DIR.mkdir(exist_ok=True)
AASIST_WEIGHTS = MODELS_DIR / "AASIST.pth"

if not AASIST_WEIGHTS.exists():
    print("  Downloading AASIST pretrained weights from clovaai/aasist...")
    import urllib.request
    url = "https://github.com/clovaai/aasist/raw/main/models/weights/AASIST.pth"
    try:
        urllib.request.urlretrieve(url, str(AASIST_WEIGHTS))
        size_mb = AASIST_WEIGHTS.stat().st_size / (1024*1024)
        print(f"  ✅ Downloaded AASIST.pth ({size_mb:.1f}MB)")
    except Exception as e:
        print(f"  ⚠️  AASIST download failed: {e}. Will use LFCC heuristic fallback.")
else:
    size_mb = AASIST_WEIGHTS.stat().st_size / (1024*1024)
    print(f"  ✅ AASIST weights found ({size_mb:.1f}MB)")

# ── Step 3: Run audio detector ─────────────────────────────────────────────────
print("\n[3/4] Running audio deepfake detection model...")
from detector import analyze_audio
result = analyze_audio(str(WAV_FILE))

print(f"\n  📊 RESULTS:")
print(f"  Verdict:        {result['verdict']}")
print(f"  Confidence:     {result['confidence']:.1f}%")
print(f"  Fake Score:     {result['fake_score']:.4f}")
print(f"  Real Score:     {result['real_score']:.4f}")
print(f"  Risk Level:     {result['risk_level']}")
print(f"  Model:          {result['model_name']}")
print(f"  Duration:       {result.get('duration_sec', 0):.1f}s")
print(f"  Device:         {result['device']}")

# ── Step 4: Generate spectrogram ───────────────────────────────────────────────
print("\n[4/4] Generating Mel spectrogram...")
SPEC_DIR = DEMO_DIR / "spectrograms"
SPEC_DIR.mkdir(exist_ok=True)
SPEC_PATH = SPEC_DIR / "test_spectrogram.png"

from spectrogram import generate_mel_spectrogram, detect_suspicious_audio_regions
regions = detect_suspicious_audio_regions(str(WAV_FILE))
spec_path = generate_mel_spectrogram(
    str(WAV_FILE),
    str(SPEC_PATH),
    suspicious_regions=regions,
    title=f"SynthGuard — {result['verdict']} ({result['confidence']:.1f}% confidence)"
)
print(f"  ✅ Spectrogram saved: {spec_path}")
print(f"  Suspicious regions detected: {len(regions)}")

# ── Save result ─────────────────────────────────────────────────────────────────
out_json = DEMO_DIR / "audio_inference_result.json"
with open(str(out_json), "w") as f:
    json.dump(result, f, indent=2)
print(f"  ✅ Result saved: {out_json}")

print(f"\n{'='*60}")
print("✅ AUDIO INFERENCE TEST COMPLETE")
print(f"{'='*60}\n")
