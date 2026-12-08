"""
Multimodal AI Consensus for SynthGuard.
Supports:
  1. Mesh API (MESH_API_KEY -> https://api.meshapi.ai/v1, default google/gemini-3-flash-preview)
  2. Direct Google Gemini API (GEMINI_API_KEY)
Provides multimodal forensic second opinion on sampled video frames and audio/music clips.
"""
import base64
import json
import logging
import os
import re
import subprocess
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)


def _encode_file_b64(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def _extract_json(text: str) -> dict:
    cleaned = text.strip()
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if m:
        cleaned = m.group(0)
    return json.loads(cleaned)


def is_consensus_enabled() -> bool:
    return bool(
        os.environ.get("MESH_API_KEY", "").strip()
        or os.environ.get("GEMINI_API_KEY", "").strip()
    )


async def _call_mesh_chat(content_parts: list[dict], timeout: float = 35.0) -> dict | None:
    mesh_key = os.environ.get("MESH_API_KEY", "").strip()
    if not mesh_key:
        return None
    base_url = os.environ.get("MESH_BASE_URL", "https://api.meshapi.ai/v1").rstrip("/")
    model = os.environ.get("MESH_MODEL", "google/gemini-3-flash-preview").strip()

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": content_parts}],
        "temperature": 0.1,
    }
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {mesh_key}"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            parsed = _extract_json(text)
            prob = float(parsed.get("ai_probability", 0.5))
            return {
                "provider": f"Mesh AI ({model})",
                "ai_probability": max(0.0, min(1.0, prob)),
                "verdict": parsed.get("verdict", "UNCERTAIN"),
                "reasoning": parsed.get("reasoning", ""),
            }
    except Exception as e:
        logger.warning(f"Mesh AI consensus failed: {e}")
        return None


async def run_gemini_video_consensus(frame_paths: list[str]) -> dict | None:
    """
    Send up to 4 evenly spaced video frames to Mesh AI (or Gemini API) for forensic
    AI-generation / deepfake inspection.
    """
    if not frame_paths or not is_consensus_enabled():
        return None

    step = max(1, len(frame_paths) // 4)
    selected = [fp for fp in frame_paths[::step][:4] if Path(fp).exists()]
    if not selected:
        return None

    prompt = (
        "You are a digital media forensics expert. Inspect these sequential video frames "
        "for signs of AI video generation (Veo, Sora, Runway, Kling, Firefly) or deepfake manipulation: "
        "unnatural skin/hair textures, warped hands/teeth/text, physics/lighting inconsistencies, "
        "or morphing between frames. If it looks like genuine camera footage or normal human video, score low (<0.2). "
        "Respond ONLY in strict JSON: "
        '{"ai_probability": <float 0.0 to 1.0>, "verdict": "<AI_GENERATED|LIKELY_REAL|UNCERTAIN>", '
        '"reasoning": "<short 1-2 sentence forensic explanation>"}'
    )

    if os.environ.get("MESH_API_KEY", "").strip():
        parts = [{"type": "text", "text": prompt}]
        for fp in selected:
            parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{_encode_file_b64(fp)}"}
            })
        res = await _call_mesh_chat(parts)
        if res is not None:
            return res

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    parts = [{"text": prompt}]
    for fp in selected:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": _encode_file_b64(fp)}})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}
    }
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed = _extract_json(text)
            prob = float(parsed.get("ai_probability", 0.5))
            return {
                "provider": "Gemini 2.5 Flash",
                "ai_probability": max(0.0, min(1.0, prob)),
                "verdict": parsed.get("verdict", "UNCERTAIN"),
                "reasoning": parsed.get("reasoning", ""),
            }
    except Exception as e:
        logger.warning(f"Gemini video consensus failed: {e}")
        return None


async def run_gemini_audio_consensus(audio_path: str, is_music: bool = False) -> dict | None:
    """
    Send a compact representative audio excerpt to Mesh AI (or Gemini API) for
    synthetic voice / AI song inspection.
    """
    if not Path(audio_path).exists() or not is_consensus_enabled():
        return None

    domain_hint = (
        "This is a music/song track. Carefully distinguish authentic human-recorded songs "
        "(real studio instruments, expressive human vocals, natural film/album mastering) from AI-generated "
        "songs (Suno, Udio). Do NOT mistake normal MP3/streaming compression, studio reverb, or pitch correction "
        "in human film/pop songs for AI generation."
        if is_music else
        "Listen for robotic prosody, phase artifacts, overly uniform breathing, or vocoder metallic buzz "
        "typical of TTS/voice cloning (ElevenLabs, Bark, XTTS) vs authentic human recording. "
        "Do NOT mistake normal microphone compression or background room noise for AI generation."
    )
    prompt = (
        f"You are an audio forensics expert. {domain_hint} "
        "Respond ONLY in strict JSON: "
        '{"ai_probability": <float 0.0 to 1.0>, "verdict": "<AI_GENERATED|LIKELY_REAL|UNCERTAIN>", '
        '"reasoning": "<short 1-2 sentence forensic explanation>"}'
    )

    if os.environ.get("MESH_API_KEY", "").strip():
        tmp_mp3 = str(Path(audio_path).with_name("consensus_clip.mp3"))
        try:
            src_ext = Path(audio_path).suffix.lower()
            src_size = os.path.getsize(audio_path)
            # Use original MP3/WAV directly if already compact, avoiding destructive 64k re-encoding
            if src_ext == ".mp3" and src_size <= 5 * 1024 * 1024:
                send_audio_path, audio_fmt = audio_path, "mp3"
            elif src_ext == ".wav" and src_size <= 5 * 1024 * 1024:
                send_audio_path, audio_fmt = audio_path, "wav"
            else:
                from ffmpeg_utils import FFMPEG_PATH
                subprocess.run(
                    [FFMPEG_PATH, "-y", "-i", audio_path, "-t", "35", "-b:a", "192k", tmp_mp3],
                    capture_output=True, timeout=20
                )
                send_audio_path, audio_fmt = tmp_mp3, "mp3"

            if Path(send_audio_path).exists() and os.path.getsize(send_audio_path) > 0:
                b64 = _encode_file_b64(send_audio_path)
                parts = [
                    {"type": "text", "text": prompt},
                    {"type": "input_audio", "input_audio": {"data": b64, "format": audio_fmt}}
                ]
                res = await _call_mesh_chat(parts)
                if res is not None:
                    return res
        except Exception as e:
            logger.warning(f"Mesh audio prep failed: {e}")
        finally:
            try:
                if Path(tmp_mp3).exists():
                    Path(tmp_mp3).unlink()
            except Exception:
                pass

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    send_path = audio_path
    temp_clip = None
    if os.path.getsize(audio_path) > 9 * 1024 * 1024:
        try:
            from ffmpeg_utils import FFMPEG_PATH
            temp_clip = str(Path(audio_path).with_name("gemini_clip.wav"))
            subprocess.run(
                [FFMPEG_PATH, "-y", "-i", audio_path, "-t", "45", "-ar", "16000", "-ac", "1", temp_clip],
                capture_output=True, timeout=20
            )
            if Path(temp_clip).exists() and os.path.getsize(temp_clip) <= 9 * 1024 * 1024:
                send_path = temp_clip
            else:
                return None
        except Exception:
            return None

    parts = [
        {"text": prompt},
        {"inline_data": {"mime_type": "audio/wav", "data": _encode_file_b64(send_path)}}
    ]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}
    }
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed = _extract_json(text)
            prob = float(parsed.get("ai_probability", 0.5))
            return {
                "provider": "Gemini 2.5 Flash",
                "ai_probability": max(0.0, min(1.0, prob)),
                "verdict": parsed.get("verdict", "UNCERTAIN"),
                "reasoning": parsed.get("reasoning", ""),
            }
    except Exception as e:
        logger.warning(f"Gemini audio consensus failed: {e}")
        return None
    finally:
        if temp_clip and Path(temp_clip).exists():
            try:
                Path(temp_clip).unlink()
            except Exception:
                pass
