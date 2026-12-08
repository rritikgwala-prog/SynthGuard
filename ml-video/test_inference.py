"""
SynthGuard Video Inference Test
=================================
Tests the complete video pipeline on a real sample.
Run: python test_inference.py

Downloads a short public-domain test video if none provided.
"""
import sys, os, json
from pathlib import Path

BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE / "ml-video"))
sys.path.insert(0, str(BASE / "ml-common"))

from dotenv import load_dotenv
load_dotenv(str(BASE / ".env"))
from ffmpeg_utils import FFMPEG_PATH
os.environ["FFMPEG_PATH"] = FFMPEG_PATH

import torch
print(f"\n{'='*60}")
print("SynthGuard — Video Inference Test")
print(f"{'='*60}")
print(f"Device: {'CUDA (' + torch.cuda.get_device_name(0) + ')' if torch.cuda.is_available() else 'CPU'}")

# ── Step 1: Get test video ─────────────────────────────────────────────────────
TEST_VIDEO = BASE / "demo" / "test_video.mp4"
if not TEST_VIDEO.exists():
    print("\n[1/4] Downloading test video (public domain)...")
    import urllib.request
    # Big Buck Bunny - 10s clip (public domain, Creative Commons)
    url = "https://www.w3schools.com/html/mov_bbb.mp4"
    try:
        urllib.request.urlretrieve(url, str(TEST_VIDEO))
        print(f"  ✅ Downloaded: {TEST_VIDEO}")
    except Exception as e:
        print(f"  ⚠️  Download failed: {e}")
        # Create a synthetic test using ffmpeg (color pattern)
        os.makedirs(str(BASE / "demo"), exist_ok=True)
        cmd = [FFMPEG_PATH, "-y", "-f", "lavfi",
               "-i", "testsrc=duration=5:size=640x480:rate=25",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=5",
               "-c:v", "libx264", "-c:a", "aac", str(TEST_VIDEO)]
        import subprocess
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        if result.returncode == 0:
            print(f"  ✅ Generated test pattern: {TEST_VIDEO}")
        else:
            print(f"  ❌ Could not create test video: {result.stderr.decode()}")
            sys.exit(1)
else:
    print(f"\n[1/4] Using existing test video: {TEST_VIDEO}")

# ── Step 2: Extract frames ─────────────────────────────────────────────────────
print("\n[2/4] Extracting frames with ffmpeg...")
FRAME_DIR = BASE / "demo" / "test_frames"
FRAME_DIR.mkdir(parents=True, exist_ok=True)

from ffmpeg_utils import get_media_info, extract_frames
info = get_media_info(str(TEST_VIDEO))
print(f"  Duration: {info['duration']:.1f}s  FPS: {info['fps']:.1f}  Size: {info['width']}x{info['height']}")
print(f"  Has audio: {info['has_audio']}")

frames = extract_frames(str(TEST_VIDEO), str(FRAME_DIR), fps=1.0, max_frames=10)
print(f"  ✅ Extracted {len(frames)} frames to {FRAME_DIR}")

# ── Step 3: Run deepfake detector ──────────────────────────────────────────────
print("\n[3/4] Running deepfake detection model...")
from detector import load_model, analyze_video, _model_name as get_model_name

print("  Loading model (first run downloads ~180MB weights)...")
model = load_model()
print(f"  ✅ Model loaded: {get_model_name}")

result = analyze_video(frames, fps_used=1.0, face_only=True)

print(f"\n  📊 RESULTS:")
print(f"  Verdict:        {result['verdict']}")
print(f"  Confidence:     {result['confidence']:.1f}%")
print(f"  Risk Level:     {result['risk_level']}")
print(f"  Fake Score:     {result['fake_score']:.4f}")
print(f"  Frames Analyzed: {result['frames_analyzed']}")
print(f"  Suspicious:     {result['suspicious_frame_count']} frames")
if result['suspicious_frames']:
    print(f"  Suspicious at:  {[f['timestamp_str'] for f in result['suspicious_frames']]}")

# ── Step 4: Generate GradCAM ───────────────────────────────────────────────────
print("\n[4/4] Generating GradCAM heatmap on most suspicious frame...")
HEATMAP_DIR = BASE / "demo" / "heatmaps"
HEATMAP_DIR.mkdir(exist_ok=True)

try:
    import cv2
    from gradcam import generate_gradcam
    # Use highest-score frame
    top_frame = max(result["frame_results"], key=lambda x: x["fake_score"])
    frame_bgr = cv2.imread(top_frame["frame_path"])
    hm = generate_gradcam(model, frame_bgr, str(HEATMAP_DIR), "test_frame",
                          face_bbox=top_frame.get("face_bbox"))
    print(f"  ✅ Heatmap saved: {hm['heatmap']}")
    print(f"  ✅ Evidence:      {hm['evidence']}")
    print(f"  ✅ Original:      {hm['original']}")
    print(f"  Note: {hm['note']}")
except Exception as e:
    print(f"  ⚠️  GradCAM: {e} (fallback used)")

# ── Save full result ────────────────────────────────────────────────────────────
out_json = BASE / "demo" / "video_inference_result.json"
with open(str(out_json), "w") as f:
    # Remove non-serializable fields
    r2 = {k: v for k, v in result.items() if k != "frame_results"}
    json.dump(r2, f, indent=2)
print(f"\n  ✅ Full result saved: {out_json}")

print(f"\n{'='*60}")
print("✅ VIDEO INFERENCE TEST COMPLETE")
print(f"{'='*60}\n")
