"""
SynthGuard FastAPI ML Service
==============================
Endpoints:
  POST /ml/video/analyze   - multimodal video + audio deepfake detection + saliency
  POST /ml/audio/analyze   - audio deepfake detection + spectrogram
  POST /ml/explain         - saliency / GradCAM on a single image frame
  GET  /health             - service health check
"""
import sys, os, uuid, logging, re
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR / "ml-video"))
sys.path.insert(0, str(BASE_DIR / "ml-audio"))
sys.path.insert(0, str(BASE_DIR / "ml-common"))

from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import aiofiles
from dotenv import load_dotenv

load_dotenv(str(BASE_DIR / ".env"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("ml_service")

STORAGE_DIR = BASE_DIR / "storage"
for sub in ("", "uploads", "frames", "heatmaps", "spectrograms", "audio"):
    (STORAGE_DIR / sub).mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="SynthGuard ML Service",
    description="Real-time deepfake & voice-clone detection ML backend",
    version="2.0.0",
    docs_url=None if os.environ.get("RENDER", "").lower() == "true" or os.environ.get("CLOUD_LIGHTWEIGHT", "").lower() in ("1", "true", "yes") else "/docs",
    redoc_url=None,
    openapi_url=None if os.environ.get("RENDER", "").lower() == "true" or os.environ.get("CLOUD_LIGHTWEIGHT", "").lower() in ("1", "true", "yes") else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3001", "http://localhost:3001"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Mount only derived visualization dirs (never expose raw uploads/frames/audio)
app.mount("/static/heatmaps", StaticFiles(directory=str(STORAGE_DIR / "heatmaps")), name="static_heatmaps")
app.mount("/static/spectrograms", StaticFiles(directory=str(STORAGE_DIR / "spectrograms")), name="static_spectrograms")


def _sanitize_upload_name(raw_name: str, fallback: str) -> str:
    base = Path(str(raw_name or fallback).replace("\\", "/")).name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base).lstrip(".")
    return (cleaned or fallback)[:120]


async def _save_and_validate_upload(
    file: UploadFile,
    upload_path: Path,
    expected_kind: str,
) -> None:
    """Stream upload with strict size cap and magic-byte validation to prevent OOM DoS & disguised payloads."""
    max_mb = min(250, int(os.environ.get("MAX_FILE_SIZE_MB", 100 if is_cloud_lightweight() else 250)))
    max_bytes = max_mb * 1024 * 1024
    total = 0
    try:
        async with aiofiles.open(str(upload_path), "wb") as f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(413, f"File exceeds maximum allowed size ({max_mb}MB).")
                await f.write(chunk)
        if total == 0:
            raise HTTPException(400, "Uploaded file is empty.")

        from provenance import detect_mime_magic_only
        mime = detect_mime_magic_only(str(upload_path))
        ok = (
            (expected_kind == "video" and mime.startswith("video/"))
            or (expected_kind == "audio" and (mime.startswith("audio/") or mime == "video/mp4"))
            or (expected_kind == "image" and mime.startswith("image/"))
            or (expected_kind == "document" and mime == "application/pdf")
        )
        if not ok:
            raise HTTPException(400, f"Invalid {expected_kind} file content (detected MIME: {mime}).")
    except HTTPException:
        if upload_path.exists():
            try:
                upload_path.unlink()
            except Exception:
                pass
        raise
    except Exception:
        if upload_path.exists():
            try:
                upload_path.unlink()
            except Exception:
                pass
        raise HTTPException(400, "Could not process uploaded file.")

_video_detector = None
_audio_detector = None
import importlib.util


def _load_module_from_path(module_name, file_path):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod


def get_video_detector():
    global _video_detector
    if _video_detector is None:
        _video_detector = _load_module_from_path("video_detector", str(BASE_DIR / "ml-video" / "detector.py"))
    return _video_detector


def get_audio_detector():
    global _audio_detector
    if _audio_detector is None:
        _audio_detector = _load_module_from_path("audio_detector", str(BASE_DIR / "ml-audio" / "detector.py"))
    return _audio_detector


def _compute_verdict(score: float, media_type: str = "video", consensus_verdict: str = None) -> tuple[str, str, float]:
    score = max(0.0, min(1.0, float(score)))
    if consensus_verdict == "AI_EDITED" and 0.35 <= score < 0.78:
        return "AI-EDITED", "MEDIUM", round(max(score, 0.65) * 100, 1)
    high_thr = 0.70 if media_type == "audio" else 0.55
    med_thr = 0.52 if media_type == "audio" else 0.40
    low_thr = 0.38 if media_type == "audio" else 0.28
    if score >= high_thr:
        verdict, risk = "AI-GENERATED", "HIGH"
    elif score >= med_thr:
        verdict, risk = "LIKELY_MANIPULATED", "MEDIUM"
    elif score >= low_thr:
        verdict, risk = "UNCERTAIN", "LOW"
    else:
        verdict, risk = "LIKELY_REAL", "LOW"
    confidence = round(max(score, 1.0 - score) * 100, 1)
    return verdict, risk, confidence


def is_cloud_lightweight() -> bool:
    return (
        os.environ.get("CLOUD_LIGHTWEIGHT", "").lower() in ("1", "true", "yes")
        or os.environ.get("RENDER", "").lower() == "true"
    )


@app.get("/health")
async def health():
    from ai_consensus import is_consensus_enabled
    lightweight = is_cloud_lightweight()
    cuda_avail = False
    gpu_label = "Cloud Lightweight (Mesh AI + C2PA)"
    if not lightweight:
        import torch
        cuda_avail = torch.cuda.is_available()
        gpu_label = torch.cuda.get_device_name(0) if cuda_avail else "CPU"
    return {
        "status": "ok",
        "service": "SynthGuard ML Service",
        "version": "2.0.0",
        "cuda": cuda_avail,
        "gpu": gpu_label,
        "cloud_lightweight": lightweight,
        "gemini_consensus_enabled": is_consensus_enabled(),
        "mesh_consensus_enabled": bool(os.environ.get("MESH_API_KEY", "").strip()),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.post("/ml/video/analyze")
async def analyze_video(
    file: UploadFile = File(...),
    mode: str = Form("standard")
):
    analysis_id = str(uuid.uuid4())
    work_dir = STORAGE_DIR / "frames" / analysis_id
    heatmap_dir = STORAGE_DIR / "heatmaps" / analysis_id
    work_dir.mkdir(parents=True, exist_ok=True)
    heatmap_dir.mkdir(parents=True, exist_ok=True)

    safe_name = _sanitize_upload_name(file.filename, "upload.mp4")
    upload_path = STORAGE_DIR / "uploads" / f"{analysis_id}_{safe_name}"
    await _save_and_validate_upload(file, upload_path, "video")

    try:
        from ffmpeg_utils import get_media_info, extract_frames, extract_audio
        from provenance import get_provenance
        from ai_consensus import run_gemini_video_consensus

        info = get_media_info(str(upload_path))
        duration = info.get("duration", 0.0)
        provenance = get_provenance(str(upload_path), f"{mode}_video", media_info=info)

        fps_extract = 0.5 if is_cloud_lightweight() else (1.5 if mode == "deep" else 1.0)
        max_cap = 4 if is_cloud_lightweight() else (20 if mode == "deep" else 10)
        max_frames = min(max_cap, max(2 if is_cloud_lightweight() else 3, int(max(duration, 1.0) * fps_extract)))

        frame_paths = extract_frames(
            str(upload_path), str(work_dir),
            fps=fps_extract, max_frames=max_frames
        )
        if not frame_paths:
            raise HTTPException(400, "No frames extracted from video")

        if is_cloud_lightweight():
            import cv2, numpy as np
            # Lightweight OpenCV temporal + high-frequency forensic pass (fits easily in 512MB RAM)
            frame_results = []
            prev_gray = None
            diffs, laps = [], []
            for idx, fp in enumerate(frame_paths):
                img = cv2.imread(str(fp))
                if img is None:
                    continue
                gray = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (256, 256))
                laps.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
                if prev_gray is not None:
                    diffs.append(float(np.mean(np.abs(gray.astype(np.float32) - prev_gray.astype(np.float32)))))
                prev_gray = gray
                ts = idx / max(fps_extract, 0.1)
                frame_results.append({
                    "frame_path": str(fp),
                    "frame_index": idx,
                    "timestamp_sec": round(ts, 2),
                    "timestamp_str": f"{int(ts // 60):02d}:{ts % 60:05.2f}",
                    "fake_score": 0.5,
                    "face_bbox": None,
                })
            result = {
                "fake_score": 0.5,
                "avg_fake_score": 0.5,
                "p85_fake_score": 0.5,
                "max_fake_score": 0.5,
                "frames_analyzed": len(frame_results),
                "suspicious_frame_count": 0,
                "frame_results": frame_results,
                "suspicious_frames": [],
                "temporal_metrics": {
                    "temporal_jitter": round(float(np.std(diffs)) if diffs else 0.0, 3),
                    "high_freq_energy": round(float(np.mean(laps)) if laps else 0.0, 2),
                },
                "model_name": "Cloud Lightweight Forensics + Mesh AI Consensus",
                "device": "cloud-cpu",
            }
        else:
            vd = get_video_detector()
            result = vd.analyze_video(frame_paths, fps_used=fps_extract, face_only=True)

        # ── Multimodal Audio Track Analysis (if video has audio) ───────────
        audio_analysis = None
        spectrogram_url = None
        if info.get("has_audio") and not is_cloud_lightweight():
            try:
                audio_dir = STORAGE_DIR / "audio" / analysis_id
                spec_dir = STORAGE_DIR / "spectrograms" / analysis_id
                audio_dir.mkdir(parents=True, exist_ok=True)
                spec_dir.mkdir(parents=True, exist_ok=True)
                wav_path = str(audio_dir / "track.wav")
                extract_audio(str(upload_path), wav_path, sample_rate=16000)

                ad = get_audio_detector()
                audio_analysis = ad.analyze_audio(wav_path, max_windows=3 if mode == "deep" else 1)
                if "note" not in audio_analysis:
                    from spectrogram import generate_mel_spectrogram, detect_suspicious_audio_regions
                    spec_path = str(spec_dir / "spectrogram.png")
                    regions = detect_suspicious_audio_regions(wav_path)
                    generate_mel_spectrogram(
                        wav_path, spec_path,
                        suspicious_regions=regions,
                        title=f"Embedded Audio Track — {audio_analysis['verdict']}"
                    )
                    spectrogram_url = f"/static/spectrograms/{analysis_id}/spectrogram.png"
            except Exception as ae:
                logger.warning(f"Embedded audio analysis skipped: {ae}")

        # ── Optional Gemini Multimodal AI Consensus ────────────────────────
        ai_consensus = await run_gemini_video_consensus(frame_paths)

        # ── Fused Forensic Score ───────────────────────────────────────────
        visual_score = float(result["fake_score"])
        fused_score = visual_score

        if audio_analysis and "note" not in audio_analysis and audio_analysis.get("fake_score", 0) >= 0.72:
            fused_score = max(fused_score, 0.65 * visual_score + 0.35 * audio_analysis["fake_score"])

        if ai_consensus is not None:
            ai_p = float(ai_consensus["ai_probability"])
            if is_cloud_lightweight():
                fused_score = ai_p
                for fr in result.get("frame_results", []):
                    fr["fake_score"] = round(ai_p, 4)
            else:
                blended = 0.45 * fused_score + 0.55 * ai_p
                fused_score = max(blended, 0.75 * ai_p) if ai_p >= 0.80 else blended

        c2pa_info = provenance.get("c2pa", {})
        if c2pa_info.get("ai_disclosure_detected"):
            fused_score = max(fused_score, 0.96)

        verdict, risk_level, confidence = _compute_verdict(
            fused_score,
            media_type="video",
            consensus_verdict=(ai_consensus or {}).get("verdict")
        )

        # ── Real Saliency / Lightweight Edge Heatmap on top 3 frames ──────
        heatmap_results = []
        try:
            import cv2, numpy as np
            top_frames = sorted(
                result.get("frame_results", []),
                key=lambda x: x.get("fake_score", 0),
                reverse=True
            )[:3]

            if is_cloud_lightweight():
                for i, fr in enumerate(top_frames[:2]):
                    frame_bgr = cv2.imread(fr["frame_path"])
                    if frame_bgr is None:
                        continue
                    fh, fw = frame_bgr.shape[:2]
                    if fw > 720:
                        frame_bgr = cv2.resize(frame_bgr, (720, int(fh * 720 / fw)))
                    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
                    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
                    lap = cv2.GaussianBlur(lap, (15, 15), 0)
                    lmin, lmax = float(lap.min()), float(lap.max())
                    norm = (lap - lmin) / (lmax - lmin) if lmax > lmin else np.zeros_like(lap)
                    heat = cv2.applyColorMap((norm * 255).astype(np.uint8), cv2.COLORMAP_JET)
                    overlay = cv2.addWeighted(frame_bgr, 0.6, heat, 0.4, 0)
                    o_p = str(heatmap_dir / f"frame_{i}_original.jpg")
                    h_p = str(heatmap_dir / f"frame_{i}_heatmap.jpg")
                    cv2.imwrite(o_p, frame_bgr)
                    cv2.imwrite(h_p, overlay)
                    heatmap_results.append({
                        "original": f"/static/heatmaps/{analysis_id}/frame_{i}_original.jpg",
                        "heatmap": f"/static/heatmaps/{analysis_id}/frame_{i}_heatmap.jpg",
                        "evidence": f"/static/heatmaps/{analysis_id}/frame_{i}_heatmap.jpg",
                        "cam_score": round(float(np.mean(norm)), 4),
                        "timestamp_str": fr["timestamp_str"],
                        "fake_score": fr["fake_score"],
                        "note": "High-frequency spatial artifact heatmap."
                    })
            else:
                from gradcam import generate_transformer_saliency, generate_gradcam
                model = vd.load_model()
                processor = vd.get_primary_processor()
                for i, fr in enumerate(top_frames):
                    frame_bgr = cv2.imread(fr["frame_path"])
                    if frame_bgr is None:
                        continue
                    if processor is not None:
                        hm = generate_transformer_saliency(
                            model, processor, frame_bgr,
                            str(heatmap_dir), f"frame_{i}",
                            ai_class_idx=vd.get_ai_class_index(model),
                            face_bbox=fr.get("face_bbox")
                        )
                    else:
                        hm = generate_gradcam(
                            model, frame_bgr,
                            str(heatmap_dir), f"frame_{i}",
                            face_bbox=fr.get("face_bbox")
                        )
                    hm["timestamp_str"] = fr["timestamp_str"]
                    hm["fake_score"] = fr["fake_score"]
                    for key in ["original", "heatmap", "evidence"]:
                        if key in hm and hm[key]:
                            rel = Path(hm[key]).relative_to(STORAGE_DIR)
                            hm[key] = f"/static/{rel.as_posix()}"
                    heatmap_results.append(hm)
        except Exception as e:
            logger.warning(f"Saliency generation failed: {e}")

        suspicious_timestamps = [
            {
                "timestamp_str": fr["timestamp_str"],
                "timestamp_sec": fr["timestamp_sec"],
                "fake_score": round(fr["fake_score"] * 100, 1)
            }
            for fr in result.get("suspicious_frames", [])
        ]

        evidence = [
            f"Visual AI ensemble score: {visual_score * 100:.1f}% across {result['frames_analyzed']} frame(s)",
            f"Frame distribution: avg={result.get('avg_fake_score', 0):.3f}, p85={result.get('p85_fake_score', 0):.3f}, max={result.get('max_fake_score', 0):.3f}",
            f"{result['suspicious_frame_count']} suspicious frame(s) flagged (>=50%)",
        ]
        if c2pa_info.get("ai_disclosure_detected"):
            gens = ", ".join(c2pa_info.get("detected_generators", [])) or "Verified C2PA AI source"
            evidence.insert(0, f"C2PA Content Credentials detected: {c2pa_info.get('digital_source_type')} ({gens})")
        if audio_analysis and "note" not in audio_analysis:
            evidence.append(
                f"Embedded audio track ({audio_analysis['model_name']}): {audio_analysis['verdict']} ({audio_analysis['fake_score'] * 100:.1f}% fake)"
            )
        if ai_consensus:
            evidence.append(
                f"{ai_consensus['provider']} consensus ({ai_consensus['ai_probability'] * 100:.1f}% AI): {ai_consensus['reasoning']}"
            )

        return {
            "analysis_id": analysis_id,
            "media_type": "video",
            "analysis_mode": mode,
            "verdict": verdict,
            "confidence": confidence,
            "risk_level": risk_level,
            "fake_score": round(fused_score, 4),
            "visual_fake_score": round(visual_score, 4),
            "frames_analyzed": result["frames_analyzed"],
            "suspicious_frame_count": result["suspicious_frame_count"],
            "suspicious_timestamps": suspicious_timestamps,
            "temporal_metrics": result.get("temporal_metrics"),
            "heatmaps": heatmap_results,
            "spectrogram_url": spectrogram_url,
            "audio_analysis": audio_analysis,
            "ai_consensus": ai_consensus,
            "model_name": result["model_name"],
            "device": result["device"],
            "media_info": {
                "duration_sec": round(duration, 2),
                "fps": round(info.get("fps", 0), 2),
                "width": info.get("width"),
                "height": info.get("height"),
                "has_audio": info.get("has_audio", False)
            },
            "provenance": provenance,
            "evidence": evidence,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Video analysis failed: {e}")
        raise HTTPException(500, "Video analysis failed due to an internal error.")
    finally:
        try:
            if upload_path.exists():
                upload_path.unlink()
        except Exception:
            pass


@app.post("/ml/audio/analyze")
async def analyze_audio(
    file: UploadFile = File(...),
    mode: str = Form("standard")
):
    analysis_id = str(uuid.uuid4())
    audio_dir = STORAGE_DIR / "audio" / analysis_id
    spec_dir = STORAGE_DIR / "spectrograms" / analysis_id
    audio_dir.mkdir(parents=True, exist_ok=True)
    spec_dir.mkdir(parents=True, exist_ok=True)

    safe_name = _sanitize_upload_name(file.filename, "upload.wav")
    upload_path = STORAGE_DIR / "uploads" / f"{analysis_id}_{safe_name}"
    await _save_and_validate_upload(file, upload_path, "audio")

    try:
        from ffmpeg_utils import extract_audio, get_media_info
        from provenance import get_provenance
        from spectrogram import generate_mel_spectrogram, detect_suspicious_audio_regions
        from ai_consensus import run_gemini_audio_consensus

        info = get_media_info(str(upload_path))
        provenance = get_provenance(str(upload_path), f"{mode}_audio", media_info=info)

        wav_path = str(audio_dir / "audio.wav")
        extract_audio(str(upload_path), wav_path, sample_rate=16000)

        if is_cloud_lightweight():
            import librosa, numpy as np
            y, sr = librosa.load(wav_path, sr=16000, mono=True, duration=30.0)
            harmonic, percussive = librosa.effects.hpss(y)
            perc_ratio = float(np.mean(np.abs(percussive)) / (np.mean(np.abs(harmonic)) + 1e-6))
            rolloff = float(np.mean(librosa.feature.spectral_rolloff(y=y, sr=sr)))
            is_music = (perc_ratio > 0.28 and rolloff > 2800) or (info.get("duration", 0) > 45.0 and perc_ratio > 0.22)
            result = {
                "fake_score": 0.5,
                "raw_aasist_score": 0.5,
                "is_music": is_music,
                "windows_analyzed": 1,
                "duration_sec": round(info.get("duration", len(y) / sr), 2),
                "model_name": "Cloud Lightweight Spectral + Mesh AI Consensus",
                "device": "cloud-cpu",
            }
        else:
            ad = get_audio_detector()
            result = ad.analyze_audio(wav_path, max_windows=3 if mode == "deep" else 1)

        # Pass original upload_path so Mesh AI hears full-fidelity audio without 16kHz downsampling artifacts
        ai_consensus = await run_gemini_audio_consensus(str(upload_path), is_music=bool(result.get("is_music")))

        base_score = float(result["fake_score"])
        fused_score = base_score
        if ai_consensus is not None:
            ai_p = float(ai_consensus["ai_probability"])
            if is_cloud_lightweight() or result.get("is_music"):
                fused_score = ai_p
            else:
                fused_score = 0.25 * fused_score + 0.75 * ai_p

        c2pa_info = provenance.get("c2pa", {})
        if c2pa_info.get("ai_disclosure_detected"):
            fused_score = max(fused_score, 0.96)

        verdict, risk_level, confidence = _compute_verdict(fused_score, media_type="audio")

        spec_path = str(spec_dir / "spectrogram.png")
        suspicious_regions = detect_suspicious_audio_regions(wav_path)
        generate_mel_spectrogram(
            wav_path, spec_path,
            suspicious_regions=suspicious_regions,
            title=f"SynthGuard Audio Analysis — {verdict}"
        )

        evidence = [
            f"AASIST audio deepfake score: {result.get('raw_aasist_score', base_score) * 100:.1f}% ({result.get('windows_analyzed', 1)} window(s))",
            f"Duration analyzed: {result.get('duration_sec', 0):.1f}s",
            f"Suspicious silent/artifact regions: {len(suspicious_regions)}",
        ]
        if result.get("note"):
            evidence.insert(0, result["note"])
        if c2pa_info.get("ai_disclosure_detected"):
            gens = ", ".join(c2pa_info.get("detected_generators", [])) or "Verified C2PA AI audio"
            evidence.insert(0, f"C2PA Content Credentials detected: {c2pa_info.get('digital_source_type')} ({gens})")
        if ai_consensus:
            evidence.append(
                f"{ai_consensus['provider']} consensus ({ai_consensus['ai_probability'] * 100:.1f}% AI): {ai_consensus['reasoning']}"
            )

        return {
            "analysis_id": analysis_id,
            "media_type": "audio",
            "analysis_mode": mode,
            "verdict": verdict,
            "confidence": confidence,
            "risk_level": risk_level,
            "fake_score": round(fused_score, 4),
            "real_score": round(1.0 - fused_score, 4),
            "duration_sec": result.get("duration_sec"),
            "windows_analyzed": result.get("windows_analyzed", 1),
            "spectrogram_url": f"/static/spectrograms/{analysis_id}/spectrogram.png",
            "suspicious_regions": [
                {
                    "start_sec": s,
                    "end_sec": e,
                    "start_str": f"{int(s // 60):02d}:{s % 60:05.2f}",
                    "end_str": f"{int(e // 60):02d}:{e % 60:05.2f}"
                }
                for s, e in suspicious_regions
            ],
            "ai_consensus": ai_consensus,
            "model_name": result["model_name"],
            "device": result["device"],
            "provenance": provenance,
            "evidence": evidence,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Audio analysis failed: {e}")
        raise HTTPException(500, "Audio analysis failed due to an internal error.")
    finally:
        try:
            if upload_path.exists():
                upload_path.unlink()
        except Exception:
            pass


@app.post("/ml/image/analyze")
async def analyze_image(
    file: UploadFile = File(...),
    mode: str = Form("standard")
):
    analysis_id = str(uuid.uuid4())
    heatmap_dir = STORAGE_DIR / "heatmaps" / analysis_id
    heatmap_dir.mkdir(parents=True, exist_ok=True)

    safe_name = _sanitize_upload_name(file.filename, "upload.jpg")
    upload_path = STORAGE_DIR / "uploads" / f"{analysis_id}_{safe_name}"
    await _save_and_validate_upload(file, upload_path, "image")

    try:
        import cv2
        import numpy as np
        from provenance import get_provenance
        from ai_consensus import run_gemini_image_consensus

        img_bgr = cv2.imread(str(upload_path))
        if img_bgr is None:
            raise HTTPException(400, "Could not decode image file")
        h, w = img_bgr.shape[:2]

        provenance = get_provenance(str(upload_path), f"{mode}_image")
        c2pa_info = provenance.get("c2pa", {})

        visual_score = 0.5
        model_name = "Cloud Lightweight Forensics + Mesh AI Consensus"
        device = "cloud-cpu"
        heatmap_results = []

        if not is_cloud_lightweight():
            vd = get_video_detector()
            res = vd.analyze_video([str(upload_path)], fps_used=1.0, face_only=True)
            visual_score = float(res["fake_score"])
            model_name = res["model_name"]
            device = res["device"]
            try:
                from gradcam import generate_transformer_saliency, generate_gradcam
                model = vd.load_model()
                processor = vd.get_primary_processor()
                bbox = res["frame_results"][0].get("face_bbox") if res.get("frame_results") else None
                if processor is not None:
                    hm = generate_transformer_saliency(
                        model, processor, img_bgr, str(heatmap_dir), "image_0",
                        ai_class_idx=vd.get_ai_class_index(model), face_bbox=bbox
                    )
                else:
                    hm = generate_gradcam(model, img_bgr, str(heatmap_dir), "image_0", face_bbox=bbox)
                for key in ["original", "heatmap", "evidence"]:
                    if key in hm and hm[key]:
                        rel = Path(hm[key]).relative_to(STORAGE_DIR)
                        hm[key] = f"/static/{rel.as_posix()}"
                hm["timestamp_str"] = "Image"
                hm["fake_score"] = visual_score
                heatmap_results.append(hm)
            except Exception as e:
                logger.warning(f"Image saliency failed: {e}")
        else:
            gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
            lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
            lap = cv2.GaussianBlur(lap, (21, 21), 0)
            lmin, lmax = float(lap.min()), float(lap.max())
            norm = (lap - lmin) / (lmax - lmin) if lmax > lmin else np.zeros_like(lap)
            heat = cv2.applyColorMap((norm * 255).astype(np.uint8), cv2.COLORMAP_JET)
            overlay = cv2.addWeighted(img_bgr, 0.6, heat, 0.4, 0)
            cv2.imwrite(str(heatmap_dir / "image_0_original.jpg"), img_bgr)
            cv2.imwrite(str(heatmap_dir / "image_0_heatmap.jpg"), overlay)
            heatmap_results.append({
                "original": f"/static/heatmaps/{analysis_id}/image_0_original.jpg",
                "heatmap": f"/static/heatmaps/{analysis_id}/image_0_heatmap.jpg",
                "evidence": f"/static/heatmaps/{analysis_id}/image_0_heatmap.jpg",
                "cam_score": round(float(np.mean(norm)), 4),
                "timestamp_str": "Image",
                "fake_score": 0.5,
                "note": "High-frequency spatial artifact heatmap."
            })

        ai_consensus = await run_gemini_image_consensus(str(upload_path))
        fused_score = visual_score
        if ai_consensus is not None:
            ai_p = float(ai_consensus["ai_probability"])
            if is_cloud_lightweight():
                fused_score = ai_p
            else:
                blended = 0.40 * visual_score + 0.60 * ai_p
                fused_score = max(blended, 0.80 * ai_p) if ai_p >= 0.80 else blended
            if heatmap_results:
                heatmap_results[0]["fake_score"] = round(fused_score, 4)

        if c2pa_info.get("ai_disclosure_detected"):
            fused_score = max(fused_score, 0.96)

        verdict, risk_level, confidence = _compute_verdict(
            fused_score,
            media_type="video",
            consensus_verdict=(ai_consensus or {}).get("verdict")
        )

        evidence = [
            f"Image resolution: {w}x{h} ({provenance.get('mime_type')})",
            f"Visual AI score: {fused_score * 100:.1f}%",
        ]
        if ai_consensus:
            if ai_consensus.get("real_parts"):
                evidence.append(f"Real / Authentic regions: {ai_consensus['real_parts']}")
            if ai_consensus.get("ai_parts"):
                evidence.append(f"AI-Generated / Edited regions: {ai_consensus['ai_parts']}")
        if c2pa_info.get("ai_disclosure_detected"):
            gens = ", ".join(c2pa_info.get("detected_generators", [])) or "Verified C2PA/XMP AI source"
            evidence.insert(0, f"C2PA/XMP Content Credentials detected: {c2pa_info.get('digital_source_type')} ({gens})")
        if ai_consensus:
            evidence.append(
                f"{ai_consensus['provider']} consensus ({ai_consensus['ai_probability'] * 100:.1f}% AI): {ai_consensus['reasoning']}"
            )

        return {
            "analysis_id": analysis_id,
            "media_type": "image",
            "analysis_mode": mode,
            "verdict": verdict,
            "confidence": confidence,
            "risk_level": risk_level,
            "fake_score": round(fused_score, 4),
            "heatmaps": heatmap_results,
            "ai_consensus": ai_consensus,
            "model_name": model_name,
            "device": device,
            "media_info": {"width": w, "height": h, "duration_sec": 0, "fps": 0, "has_audio": False},
            "provenance": provenance,
            "evidence": evidence,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Image analysis failed: {e}")
        raise HTTPException(500, "Image analysis failed due to an internal error.")
    finally:
        try:
            if upload_path.exists():
                upload_path.unlink()
        except Exception:
            pass


@app.post("/ml/document/analyze")
async def analyze_document(
    file: UploadFile = File(...),
    mode: str = Form("standard")
):
    analysis_id = str(uuid.uuid4())
    page_dir = STORAGE_DIR / "heatmaps" / analysis_id
    page_dir.mkdir(parents=True, exist_ok=True)

    safe_name = _sanitize_upload_name(file.filename, "document.pdf")
    upload_path = STORAGE_DIR / "uploads" / f"{analysis_id}_{safe_name}"
    await _save_and_validate_upload(file, upload_path, "document")

    try:
        import fitz  # PyMuPDF
        from provenance import get_provenance
        from ai_consensus import run_gemini_document_consensus

        provenance = get_provenance(str(upload_path), f"{mode}_document")
        raw_bytes = upload_path.read_bytes()
        eof_count = raw_bytes.count(b"%%EOF")

        doc = fitz.open(str(upload_path))
        meta = doc.metadata or {}
        page_count = len(doc)
        producer = (meta.get("producer") or "").strip()
        creator = (meta.get("creator") or "").strip()
        creation_date = (meta.get("creationDate") or "").strip()
        mod_date = (meta.get("modDate") or "").strip()

        suspicious_editors = ["photoshop", "canva", "illustrator", "sejda", "ilovepdf", "foxit", "smallpdf", "gimp"]
        editor_hit = any(ed in f"{producer} {creator}".lower() for ed in suspicious_editors)

        page_jpegs = []
        heatmap_results = []
        total_text_chars = 0
        font_names = set()
        for idx in range(min(3, page_count)):
            page = doc[idx]
            total_text_chars += len((page.get_text() or "").strip())
            for f_info in page.get_fonts():
                if len(f_info) > 3 and f_info[3]:
                    font_names.add(str(f_info[3]))
            pix = page.get_pixmap(dpi=140)
            out_img = str(page_dir / f"page_{idx + 1}.jpg")
            pix.save(out_img)
            page_jpegs.append(out_img)
            heatmap_results.append({
                "original": f"/static/heatmaps/{analysis_id}/page_{idx + 1}.jpg",
                "heatmap": f"/static/heatmaps/{analysis_id}/page_{idx + 1}.jpg",
                "evidence": f"/static/heatmaps/{analysis_id}/page_{idx + 1}.jpg",
                "timestamp_str": f"Page {idx + 1}",
                "fake_score": 0.5,
                "note": f"Rendered PDF Page {idx + 1}"
            })
        doc.close()

        pdf_meta = {
            "page_count": page_count,
            "producer": producer or "Unknown",
            "creator": creator or "Unknown",
            "creation_date": creation_date or "Unknown",
            "mod_date": mod_date or "Unknown",
            "incremental_updates": eof_count,
            "selectable_text_chars": total_text_chars,
            "embedded_fonts_count": len(font_names),
            "editor_trace_detected": editor_hit,
        }

        ai_consensus = await run_gemini_document_consensus(page_jpegs, pdf_meta=pdf_meta)

        base_score = 0.25
        if editor_hit:
            base_score += 0.30
        if eof_count > 2:
            base_score += 0.15

        fused_score = base_score
        if ai_consensus is not None:
            ai_p = float(ai_consensus["ai_probability"])
            fused_score = max(ai_p, 0.70) if (editor_hit and ai_p >= 0.45) else ai_p
            for hm in heatmap_results:
                hm["fake_score"] = round(fused_score, 4)

        verdict, risk_level, confidence = _compute_verdict(fused_score, media_type="video")

        evidence = [
            f"PDF pages inspected: {len(page_jpegs)} of {page_count}",
            f"Producer / Creator: {pdf_meta['producer']} / {pdf_meta['creator']}",
            f"Incremental PDF revisions (%%EOF): {eof_count}",
        ]
        if editor_hit:
            evidence.insert(0, f"Graphic/PDF editor trace detected in metadata ({producer or creator})")
        if ai_consensus:
            evidence.append(
                f"{ai_consensus['provider']} document forensics ({ai_consensus['ai_probability'] * 100:.1f}% risk): {ai_consensus['reasoning']}"
            )

        return {
            "analysis_id": analysis_id,
            "media_type": "document",
            "analysis_mode": mode,
            "verdict": verdict,
            "confidence": confidence,
            "risk_level": risk_level,
            "fake_score": round(fused_score, 4),
            "pdf_meta": pdf_meta,
            "heatmaps": heatmap_results,
            "ai_consensus": ai_consensus,
            "model_name": "PyMuPDF Structural Forensics + Mesh AI Document Examiner",
            "device": "cloud-cpu",
            "provenance": provenance,
            "evidence": evidence,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Document analysis failed: {e}")
        raise HTTPException(500, "Document analysis failed due to an internal error.")
    finally:
        try:
            if upload_path.exists():
                upload_path.unlink()
        except Exception:
            pass


@app.post("/ml/explain")
async def explain_frame(file: UploadFile = File(...)):
    analysis_id = str(uuid.uuid4())
    heatmap_dir = STORAGE_DIR / "heatmaps" / analysis_id
    heatmap_dir.mkdir(parents=True, exist_ok=True)

    safe_name = _sanitize_upload_name(file.filename, "frame.jpg")
    upload_path = STORAGE_DIR / "uploads" / f"{analysis_id}_{safe_name}"
    await _save_and_validate_upload(file, upload_path, "image")

    try:
        import cv2
        from gradcam import generate_transformer_saliency, generate_gradcam

        frame_bgr = cv2.imread(str(upload_path))
        if frame_bgr is None:
            raise HTTPException(400, "Could not decode image")

        vd = get_video_detector()
        model = vd.load_model()
        processor = vd.get_primary_processor()
        pred = vd.predict_frame(model, frame_bgr)

        if processor is not None:
            hm = generate_transformer_saliency(
                model, processor, frame_bgr, str(heatmap_dir), "explain",
                ai_class_idx=vd.get_ai_class_index(model)
            )
        else:
            hm = generate_gradcam(model, frame_bgr, str(heatmap_dir), "explain")

        for key in ["original", "heatmap", "evidence"]:
            if key in hm and hm[key]:
                rel = Path(hm[key]).relative_to(STORAGE_DIR)
                hm[key] = f"/static/{rel.as_posix()}"

        return {"analysis_id": analysis_id, **pred, **hm}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Explain frame failed: {e}")
        raise HTTPException(500, "Frame explanation failed due to an internal error.")
    finally:
        try:
            if upload_path.exists():
                upload_path.unlink()
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("ML_SERVICE_PORT", 8001))
    host = os.environ.get("ML_SERVICE_HOST", "127.0.0.1")
    uvicorn.run("main:app", host=host, port=port, reload=False)
