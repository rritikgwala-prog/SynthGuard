"""
FFmpeg utilities for SynthGuard ML pipeline.
Uses FFMPEG_PATH from environment variable.
"""
import os
import shutil
import subprocess
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ── Locate ffmpeg ─────────────────────────────────────────────────────────────
def _resolve_binary(env_var: str, exe_name: str) -> str:
    env_val = os.environ.get(env_var, "").strip()
    if env_val and Path(env_val).exists():
        return env_val
    found = shutil.which(exe_name)
    if found:
        return found
    return env_val or exe_name


FFMPEG_PATH = _resolve_binary("FFMPEG_PATH", "ffmpeg")
FFPROBE_PATH = _resolve_binary("FFPROBE_PATH", "ffprobe")


def _run(cmd: list, timeout: int = 120) -> subprocess.CompletedProcess:
    """Run a subprocess command and raise on failure."""
    logger.debug("Running: %s", " ".join(str(c) for c in cmd))
    result = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg error (code {result.returncode}):\n{result.stderr}"
        )
    return result


def get_media_info(input_path: str) -> dict:
    """Return duration, fps, width, height, has_audio via ffprobe."""
    cmd = [
        FFPROBE_PATH, "-v", "quiet",
        "-print_format", "json",
        "-show_streams", "-show_format",
        str(input_path)
    ]
    result = _run(cmd)
    data = json.loads(result.stdout)

    info = {"duration": 0.0, "fps": 1.0, "width": 0, "height": 0, "has_audio": False, "tags": {}}
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            info["width"] = stream.get("width", 0)
            info["height"] = stream.get("height", 0)
            fps_str = stream.get("r_frame_rate", "25/1")
            num, den = fps_str.split("/")
            info["fps"] = float(num) / max(float(den), 1)
        elif stream.get("codec_type") == "audio":
            info["has_audio"] = True
    fmt = data.get("format", {})
    info["duration"] = float(fmt.get("duration", 0))
    info["tags"] = fmt.get("tags", {}) or {}
    return info


def extract_frames(
    input_path: str,
    output_dir: str,
    fps: float = 1.0,
    max_frames: int = 50
) -> list:
    """
    Extract frames from video at given FPS.
    Returns sorted list of extracted frame paths.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    pattern = str(Path(output_dir) / "frame_%04d.jpg")
    cmd = [
        FFMPEG_PATH, "-y",
        "-i", str(input_path),
        "-vf", f"fps={fps}",
        "-q:v", "2",
        "-frames:v", str(max_frames),
        pattern
    ]
    _run(cmd)
    frames = sorted(Path(output_dir).glob("frame_*.jpg"))
    return [str(f) for f in frames]


def extract_audio(input_path: str, output_path: str, sample_rate: int = 16000) -> str:
    """
    Extract audio from video/audio file as mono WAV at target sample rate.
    Returns output_path.
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG_PATH, "-y",
        "-i", str(input_path),
        "-vn",                   # no video
        "-acodec", "pcm_s16le",  # 16-bit PCM
        "-ar", str(sample_rate), # sample rate
        "-ac", "1",              # mono
        str(output_path)
    ]
    _run(cmd)
    return str(output_path)


def get_video_thumbnail(input_path: str, output_path: str, timestamp: float = 1.0) -> str:
    """Extract a single frame thumbnail from video."""
    cmd = [
        FFMPEG_PATH, "-y",
        "-ss", str(timestamp),
        "-i", str(input_path),
        "-vframes", "1",
        "-q:v", "2",
        str(output_path)
    ]
    _run(cmd)
    return str(output_path)
