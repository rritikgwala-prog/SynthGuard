"""
Provenance utilities for SynthGuard.
Computes SHA-256, detects MIME type, extracts file metadata,
and inspects C2PA Content Credentials / AI provenance markers.
"""
import hashlib
import mimetypes
import os
import re
from datetime import datetime, timezone
from pathlib import Path


MIME_SIGNATURES = {
    b"\x00\x00\x00\x18ftypmp42": "video/mp4",
    b"\x00\x00\x00\x20ftyp": "video/mp4",
    b"ftyp": "video/mp4",
    b"\x1aE\xdf\xa3": "video/webm",
    b"\xff\xfb": "audio/mpeg",
    b"\xff\xf3": "audio/mpeg",
    b"\xff\xf2": "audio/mpeg",
    b"ID3": "audio/mpeg",
    b"fLaC": "audio/flac",
    b"OggS": "audio/ogg",
}

ALLOWED_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv", ".webm",
    ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac"
}

ALLOWED_MIMES = {
    "video/mp4", "video/quicktime", "video/x-msvideo",
    "video/x-matroska", "video/webm",
    "audio/mpeg", "audio/wav", "audio/x-wav",
    "audio/flac", "audio/ogg", "audio/mp4", "audio/aac"
}


def compute_sha256(file_path: str) -> str:
    """Compute SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def detect_mime(file_path: str) -> str:
    """Detect MIME type from file magic bytes + extension."""
    with open(file_path, "rb") as f:
        header = f.read(32)

    if header[:4] == b"RIFF" and len(header) >= 12:
        if header[8:12] == b"WAVE":
            return "audio/wav"
        if header[8:12] == b"AVI ":
            return "video/x-msvideo"

    if header[4:8] == b"ftyp":
        ext = Path(file_path).suffix.lower()
        if ext in {".m4a", ".aac"}:
            return "audio/mp4"
        if ext == ".mov":
            return "video/quicktime"
        return "video/mp4"

    for sig, mime in MIME_SIGNATURES.items():
        if header[4:4 + len(sig)] == sig or header[:len(sig)] == sig:
            return mime

    mime, _ = mimetypes.guess_type(file_path)
    return mime or "application/octet-stream"


def validate_file(file_path: str) -> tuple[bool, str]:
    """
    Validate file extension and MIME type.
    Returns (is_valid, reason).
    """
    ext = Path(file_path).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, f"Extension '{ext}' not allowed"
    mime = detect_mime(file_path)
    if not any(m in mime for m in ["video", "audio"]):
        return False, f"MIME type '{mime}' not allowed"
    size_mb = os.path.getsize(file_path) / (1024 * 1024)
    max_mb = float(os.environ.get("MAX_FILE_SIZE_MB", 500))
    if size_mb > max_mb:
        return False, f"File too large: {size_mb:.1f}MB > {max_mb}MB"
    return True, "ok"


def inspect_c2pa_provenance(file_path: str, media_info: dict = None) -> dict:
    """
    Inspect C2PA Content Credentials (JUMBF boxes) and container metadata
    for verified AI generation markers (e.g. trainedAlgorithmicMedia, SynthID,
    Firefly, ElevenLabs, Sora).
    """
    c2pa_present = False
    ai_disclosure = False
    generators = []
    digital_source_type = None
    metadata_notes = []

    file_size = os.path.getsize(file_path)
    # Read first 2MB and last 2MB where container/JUMBF/ID3 metadata lives
    chunks = []
    with open(file_path, "rb") as f:
        chunks.append(f.read(2 * 1024 * 1024))
        if file_size > 2 * 1024 * 1024:
            f.seek(max(0, file_size - 2 * 1024 * 1024))
            chunks.append(f.read(2 * 1024 * 1024))
    blob = b"".join(chunks)

    if b"jumdc2pa" in blob or (b"jumb" in blob and b"c2pa" in blob) or b"application/c2pa" in blob:
        c2pa_present = True
        metadata_notes.append("C2PA Content Credentials (JUMBF manifest) found in file")

    if b"trainedAlgorithmicMedia" in blob:
        ai_disclosure = True
        digital_source_type = "trainedAlgorithmicMedia"
        metadata_notes.append("C2PA DigitalSourceType: trainedAlgorithmicMedia (AI-generated)")
    elif b"compositeWithTrainedAlgorithmicMedia" in blob:
        ai_disclosure = True
        digital_source_type = "compositeWithTrainedAlgorithmicMedia"
        metadata_notes.append("C2PA DigitalSourceType: compositeWithTrainedAlgorithmicMedia")

    # Search only near C2PA/XMP regions if C2PA is present to avoid false hits in raw media streams
    if c2pa_present:
        c2pa_idx = blob.find(b"c2pa")
        c2pa_window = blob[max(0, c2pa_idx - 256):min(len(blob), c2pa_idx + 16384)]
        known_generators = [
            (b"SynthID", "Google SynthID"),
            (b"Google", "Google AI / Veo"),
            (b"Firefly", "Adobe Firefly"),
            (b"Adobe", "Adobe Content Credentials"),
            (b"ElevenLabs", "ElevenLabs Voice AI"),
            (b"OpenAI", "OpenAI / Sora"),
            (b"Runway", "RunwayML"),
        ]
        for marker, label in known_generators:
            if re.search(re.escape(marker), c2pa_window, re.IGNORECASE):
                if label not in generators:
                    generators.append(label)

    # Also check ffprobe tags if available
    if media_info:
        tags = media_info.get("tags", {}) or {}
        tag_text = " ".join(f"{k}:{v}" for k, v in tags.items())
        if "Google" in tag_text and "produced by Google" in tag_text:
            metadata_notes.append("Container tag indicates Google media muxer")

    return {
        "c2pa_present": c2pa_present,
        "ai_disclosure_detected": ai_disclosure,
        "digital_source_type": digital_source_type,
        "detected_generators": generators,
        "notes": metadata_notes,
    }


def get_provenance(file_path: str, analysis_mode: str = "standard", media_info: dict = None) -> dict:
    """
    Build provenance record for an uploaded file.
    """
    path = Path(file_path)
    stat = path.stat()
    sha256 = compute_sha256(file_path)
    mime = detect_mime(file_path)
    ext = path.suffix.lower()
    media_type = "video" if "video" in mime else "audio"
    c2pa_info = inspect_c2pa_provenance(file_path, media_info=media_info)

    note = (
        "C2PA Content Credentials indicate AI-generated media."
        if c2pa_info["ai_disclosure_detected"]
        else "SHA-256 hash confirms file integrity for this session. No C2PA AI manifest found (metadata may have been stripped)."
    )

    return {
        "filename": path.name,
        "sha256": sha256,
        "mime_type": mime,
        "file_extension": ext,
        "media_type": media_type,
        "file_size_bytes": stat.st_size,
        "file_size_mb": round(stat.st_size / (1024 * 1024), 3),
        "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
        "analysis_mode": analysis_mode,
        "c2pa": c2pa_info,
        "note": note,
    }
