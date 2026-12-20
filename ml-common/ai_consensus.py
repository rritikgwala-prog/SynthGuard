"""
Multimodal AI Consensus for SynthGuard.
Supports:
  1. Mesh API (MESH_API_KEY -> https://api.meshapi.ai/v1, default google/gemini-3-flash-preview)
  2. Direct Google Gemini API (GEMINI_API_KEY)
Provides multimodal forensic inspection for Video, Image, Audio/Music, and PDF Documents.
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


def _encode_image_b64_compact(path: str, max_dim: int = 768) -> str:
    try:
        import cv2
        img = cv2.imread(str(path))
        if img is not None:
            h, w = img.shape[:2]
            if max(h, w) > max_dim:
                scale = max_dim / float(max(h, w))
                img = cv2.resize(img, (int(w * scale), int(h * scale)))
            ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            if ok:
                return base64.b64encode(buf.tobytes()).decode("utf-8")
    except Exception:
        pass
    return _encode_file_b64(path)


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


async def _call_mesh_chat(content_parts: list[dict], timeout: float = 40.0) -> dict | None:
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
            res = {
                "provider": f"Mesh AI ({model})",
                "ai_probability": max(0.0, min(1.0, prob)),
                "verdict": parsed.get("verdict", "UNCERTAIN"),
                "reasoning": parsed.get("reasoning", ""),
            }
            if parsed.get("real_parts"):
                res["real_parts"] = parsed["real_parts"]
            if parsed.get("ai_parts"):
                res["ai_parts"] = parsed["ai_parts"]
            return res
    except Exception as e:
        logger.warning(f"Mesh AI consensus failed: {e}")
        return None


async def _call_gemini_vision(prompt: str, image_paths: list[str], mime: str = "image/jpeg") -> dict | None:
    if os.environ.get("MESH_API_KEY", "").strip():
        parts = [{"type": "text", "text": prompt}]
        for fp in image_paths:
            b64 = _encode_image_b64_compact(fp) if mime == "image/jpeg" else _encode_file_b64(fp)
            parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64}"}
            })
        res = await _call_mesh_chat(parts)
        if res is not None:
            return res

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    parts = [{"text": prompt}]
    for fp in image_paths:
        parts.append({"inline_data": {"mime_type": mime, "data": _encode_file_b64(fp)}})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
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
        logger.warning(f"Gemini vision consensus failed: {e}")
        return None


_VISUAL_FORENSIC_PROMPT = (
    "You are an expert digital media forensics analyst. Inspect carefully for ALL THREE categories:\n"
    "1) FULLY AI-GENERATED (score 0.80-1.0, AI_GENERATED): Synthetic scene/person (Veo, Sora, Gemini, Midjourney, FLUX).\n"
    "2) HYBRID / AI-EDITED (score 0.48-0.75, AI_EDITED): Real human subject/face preserved, BUT background, studio lighting, "
    "dramatic B&W grading, clothing, or skin texture was restyled/replaced by AI (e.g., Gemini image edit, Photoshop AI, Remini). "
    "Clues: real skin pores/asymmetry combined with unnaturally clean studio gradient background, missing camera noise, or garbled watch/accessory text.\n"
    "3) AUTHENTIC CAMERA PHOTO/VIDEO (score 0.0-0.25, LIKELY_REAL): Natural lighting, coherent background, real sensor grain.\n\n"
    "Check: small text/signs/watch dials, hands/utensils, background faces, lighting consistency between subject and background, and corner watermarks.\n"
    "Respond ONLY in strict JSON: "
    '{"ai_probability": <float 0.0 to 1.0>, "verdict": "<AI_GENERATED|AI_EDITED|LIKELY_REAL|UNCERTAIN>", '
    '"real_parts": "<short note on what looks real, or None>", '
    '"ai_parts": "<short note on what looks AI-generated/edited, or None>", '
    '"reasoning": "<short 1-2 sentence forensic explanation>"}'
)


async def run_gemini_video_consensus(frame_paths: list[str]) -> dict | None:
    if not frame_paths or not is_consensus_enabled():
        return None
    step = max(1, len(frame_paths) // 4)
    selected = [fp for fp in frame_paths[::step][:4] if Path(fp).exists()]
    if not selected:
        return None
    return await _call_gemini_vision(_VISUAL_FORENSIC_PROMPT, selected, mime="image/jpeg")


async def run_gemini_image_consensus(image_path: str) -> dict | None:
    if not Path(image_path).exists() or not is_consensus_enabled():
        return None
    ext = Path(image_path).suffix.lower()
    mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
    return await _call_gemini_vision(_VISUAL_FORENSIC_PROMPT, [image_path], mime=mime)


async def run_gemini_document_consensus(page_image_paths: list[str], pdf_meta: dict = None) -> dict | None:
    if not page_image_paths or not is_consensus_enabled():
        return None
    meta_summary = json.dumps(pdf_meta or {}, default=str)
    prompt = (
        "You are a forensic document examiner. Current year is 2026 (dates in 2026 are NOT future dates). "
        f"Inspect these rendered PDF page(s) and structural metadata ({meta_summary}) to distinguish:\n"
        "1) GENUINE / REAL DOCUMENTS (score <= 0.25, LIKELY_REAL): Authentic university question banks, college notices, resumes, "
        "official forms, or computer-generated invoices exported from Microsoft Word / Google Docs / LibreOffice / Chrome / ReportLab "
        "with selectable vector text (selectable_text_chars > 50), consistent typography, and coherent institutional details.\n"
        "2) AI-GENERATED OR FORGED / TAMPERED DOCUMENTS (score >= 0.60, AI_GENERATED): Synthetic AI-rendered document images (garbled text/QR, "
        "no selectable text or nonsensical math/IDs) OR tampered PDFs showing mismatched fonts/overlays on amounts/dates/names or Photoshop/Canva/editor traces.\n\n"
        "Do NOT falsely flag genuine academic/office PDFs just because they are neatly formatted. "
        "Respond ONLY in strict JSON: "
        '{"ai_probability": <float 0.0 to 1.0>, '
        '"verdict": "<AI_GENERATED|LIKELY_REAL|UNCERTAIN>", '
        '"reasoning": "<short 1-2 sentence forensic explanation>"}'
    )
    return await _call_gemini_vision(prompt, page_image_paths[:3], mime="image/jpeg")


async def run_gemini_audio_consensus(audio_path: str, is_music: bool = False) -> dict | None:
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
