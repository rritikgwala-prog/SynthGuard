"""
SynthGuard Video Deepfake & AI-Generation Detector
===================================================
Dual-model forensic pipeline:
  1. Primary AI-vs-Human scene model: Ateeqq/ai-vs-human-image-detector (SigLIP)
  2. Face Deepfake model: dima806/deepfake_vs_real_image_detection (ViT-B/16)
  3. Fallback: timm EfficientNet-B4

Pipeline:
  Video -> ffmpeg frames -> Full-frame AI check + OpenCV face crop check
  -> Temporal aggregation -> Calibrated Verdict & Confidence
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ml-common'))

import cv2
import torch
import torch.nn.functional as F
import numpy as np
from PIL import Image
from pathlib import Path
from torchvision import transforms
import logging

logger = logging.getLogger(__name__)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
CACHE_DIR = str(Path(__file__).parent.parent / "models" / "hf_cache")
logger.info(f"Video detector using device: {DEVICE}")

TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406],
                         std=[0.229, 0.224, 0.225])
])

# ── Face detector (OpenCV DNN) ─────────────────────────────────────────────────
_face_net = None

def get_face_net():
    global _face_net
    if _face_net is None:
        protoPath = str(Path(__file__).parent.parent / "models" / "face_detector" / "deploy.prototxt")
        modelPath = str(Path(__file__).parent.parent / "models" / "face_detector" / "res10_300x300_ssd_iter_140000.caffemodel")
        if os.path.exists(protoPath) and os.path.exists(modelPath):
            _face_net = cv2.dnn.readNetFromCaffe(protoPath, modelPath)
        else:
            logger.warning("Face detector models not found.")
    return _face_net


def detect_faces(frame_bgr: np.ndarray, conf_threshold: float = 0.5) -> list:
    """Detect faces using OpenCV DNN. Returns list of (x, y, w, h)."""
    net = get_face_net()
    if net is None:
        return []

    (h, w) = frame_bgr.shape[:2]
    blob = cv2.dnn.blobFromImage(
        cv2.resize(frame_bgr, (300, 300)), 1.0, (300, 300), (104.0, 177.0, 123.0)
    )
    net.setInput(blob)
    detections = net.forward()

    faces = []
    for i in range(0, detections.shape[2]):
        confidence = detections[0, 0, i, 2]
        if confidence > conf_threshold:
            box = detections[0, 0, i, 3:7] * np.array([w, h, w, h])
            (startX, startY, endX, endY) = box.astype("int")
            startX, startY = max(0, startX), max(0, startY)
            endX, endY = min(w, endX), min(h, endY)
            if endX > startX and endY > startY:
                faces.append((startX, startY, endX - startX, endY - startY))
    return faces


def crop_face(frame_bgr: np.ndarray, face: tuple, padding: float = 0.25) -> np.ndarray:
    """Crop face region with padding."""
    x, y, w, h = face
    H, W = frame_bgr.shape[:2]
    px = int(w * padding)
    py = int(h * padding)
    startX = max(0, x - px)
    startY = max(0, y - py)
    endX = min(W, x + w + px)
    endY = min(H, y + h + py)
    return frame_bgr[startY:endY, startX:endX]


# ── Cached Model Loaders ───────────────────────────────────────────────────────
_model = None           # Primary AI-vs-Human model (or fallback)
_processor = None
_model_name = None

_face_model = None      # Face-swap deepfake ViT model
_face_processor = None
_face_model_name = None


def _load_hf_pair(model_id: str):
    from transformers import AutoImageProcessor, AutoModelForImageClassification
    try:
        proc = AutoImageProcessor.from_pretrained(model_id, cache_dir=CACHE_DIR, local_files_only=True)
        mod = AutoModelForImageClassification.from_pretrained(model_id, cache_dir=CACHE_DIR, local_files_only=True)
    except Exception:
        proc = AutoImageProcessor.from_pretrained(model_id, cache_dir=CACHE_DIR)
        mod = AutoModelForImageClassification.from_pretrained(model_id, cache_dir=CACHE_DIR)
    mod = mod.to(DEVICE)
    mod.eval()
    return mod, proc


def load_model():
    """Load and cache primary AI-vs-Human + secondary Deepfake face models."""
    global _model, _processor, _model_name, _face_model, _face_processor, _face_model_name
    if _model is not None:
        return _model

    # 1. Primary: Ateeqq/ai-vs-human-image-detector (SigLIP)
    try:
        logger.info("Loading Ateeqq/ai-vs-human-image-detector...")
        _model, _processor = _load_hf_pair("Ateeqq/ai-vs-human-image-detector")
        _model_name = "Ateeqq/ai-vs-human-image-detector (SigLIP) + ViT-B/16 Ensemble"
        logger.info("Loaded Ateeqq/ai-vs-human-image-detector")
    except Exception as e:
        logger.warning(f"Primary AI detector load failed: {e}")

    # 2. Face Deepfake model: dima806/deepfake_vs_real_image_detection
    try:
        logger.info("Loading dima806/deepfake_vs_real_image_detection...")
        _face_model, _face_processor = _load_hf_pair("dima806/deepfake_vs_real_image_detection")
        _face_model_name = "dima806/deepfake_vs_real_image_detection (ViT-B/16)"
        if _model is None:
            _model, _processor = _face_model, _face_processor
            _model_name = _face_model_name
        logger.info("Loaded dima806/deepfake_vs_real_image_detection")
    except Exception as e:
        logger.warning(f"Face deepfake model load failed: {e}")

    # 3. Fallback: timm EfficientNet-B4
    if _model is None:
        import timm
        logger.info("Loading timm EfficientNet-B4 fallback...")
        model = timm.create_model("efficientnet_b4", pretrained=True, num_classes=2)
        weights_path = Path(__file__).parent.parent / "models" / "efficientnet_b4_deepfake.pth"
        if weights_path.exists():
            state = torch.load(str(weights_path), map_location=DEVICE)
            model.load_state_dict(state, strict=False)
        model = model.to(DEVICE)
        model.eval()
        _model = model
        _model_name = "timm EfficientNet-B4 (fallback)"

    return _model


def get_primary_processor():
    load_model()
    return _processor


def get_ai_class_index(model) -> int:
    labels = getattr(model.config, "id2label", {})
    for k, v in labels.items():
        vl = str(v).lower()
        if any(tok in vl for tok in ("ai", "fake", "artificial", "deepfake", "generated")):
            return int(k)
    return 0


def _hf_predict(model, processor, pil_img: Image.Image) -> tuple[float, float]:
    inputs = processor(images=pil_img, return_tensors="pt")
    inputs = {k: v.to(DEVICE) for k, v in inputs.items()}
    with torch.no_grad():
        logits = model(**inputs).logits
        probs = F.softmax(logits, dim=-1).cpu().numpy()[0]
    ai_idx = get_ai_class_index(model)
    human_idx = 1 - ai_idx if len(probs) == 2 else next(
        (int(k) for k, v in model.config.id2label.items() if "real" in str(v).lower() or "hum" in str(v).lower()),
        1
    )
    return float(probs[ai_idx]), float(probs[human_idx])


def _timm_predict(pil_img: Image.Image) -> tuple[float, float]:
    tensor = TRANSFORM(pil_img).unsqueeze(0).to(DEVICE)
    with torch.no_grad():
        logits = _model(tensor)
        probs = F.softmax(logits, dim=-1).cpu().numpy()[0]
    return float(probs[1]), float(probs[0])


def predict_frame(model, frame_bgr: np.ndarray, face_crop_bgr: np.ndarray = None) -> dict:
    """
    Run ensemble prediction on a BGR frame (and optional face crop).
    Returns: { 'fake_score': float, 'real_score': float, 'label': str, 'scene_ai_score': float, 'face_fake_score': float | None }
    """
    load_model()
    rgb_full = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    pil_full = Image.fromarray(rgb_full)

    if _processor is not None:
        scene_fake, _ = _hf_predict(_model, _processor, pil_full)
    else:
        scene_fake, _ = _timm_predict(pil_full)

    face_fake = None
    if _face_model is not None and _face_processor is not None:
        target_bgr = face_crop_bgr if face_crop_bgr is not None else frame_bgr
        pil_face = Image.fromarray(cv2.cvtColor(target_bgr, cv2.COLOR_BGR2RGB))
        face_fake, _ = _hf_predict(_face_model, _face_processor, pil_face)

    if face_fake is not None and face_crop_bgr is not None:
        # Face detected: combine general AI detector with face-swap deepfake detector
        fake_score = 0.55 * scene_fake + 0.45 * face_fake
    elif face_fake is not None and _model is not _face_model:
        # No face detected: trust full-scene AI detector strongly, mild weight on ViT
        fake_score = 0.80 * scene_fake + 0.20 * face_fake
    else:
        fake_score = scene_fake

    fake_score = float(np.clip(fake_score, 0.0, 1.0))
    real_score = 1.0 - fake_score
    label = "FAKE" if fake_score >= 0.5 else "REAL"
    return {
        "fake_score": fake_score,
        "real_score": real_score,
        "scene_ai_score": round(scene_fake, 4),
        "face_fake_score": round(face_fake, 4) if face_fake is not None else None,
        "label": label,
    }


def _temporal_consistency_metrics(frame_paths: list) -> dict:
    """Measure frame-to-frame luminance/edge consistency across consecutive frames."""
    if len(frame_paths) < 2:
        return {"temporal_jitter": 0.0, "high_freq_energy": 0.0}

    diffs = []
    hf_energies = []
    prev_gray = None

    for fp in frame_paths[:20]:
        img = cv2.imread(str(fp), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        small = cv2.resize(img, (256, 256))
        lap_var = float(cv2.Laplacian(small, cv2.CV_64F).var())
        hf_energies.append(lap_var)
        if prev_gray is not None:
            diff = float(np.mean(np.abs(small.astype(np.float32) - prev_gray.astype(np.float32))))
            diffs.append(diff)
        prev_gray = small

    return {
        "temporal_jitter": round(float(np.std(diffs)) if diffs else 0.0, 3),
        "high_freq_energy": round(float(np.mean(hf_energies)) if hf_energies else 0.0, 2),
    }


def analyze_video(
    frame_paths: list,
    fps_used: float = 1.0,
    face_only: bool = True
) -> dict:
    """
    Analyze extracted video frames using dual-model ensemble + temporal metrics.
    """
    model = load_model()
    frame_results = []
    suspicious_frames = []

    for i, fpath in enumerate(frame_paths):
        frame_bgr = cv2.imread(str(fpath))
        if frame_bgr is None:
            continue

        timestamp = i / max(fps_used, 0.1)
        faces = detect_faces(frame_bgr)
        face_crop = None
        face_bbox = None
        face_detected = False

        if faces and face_only:
            largest = max(faces, key=lambda f: f[2] * f[3])
            face_crop = crop_face(frame_bgr, largest)
            face_bbox = largest
            face_detected = True

        result = predict_frame(model, frame_bgr, face_crop_bgr=face_crop)
        result["frame_path"] = str(fpath)
        result["frame_index"] = i
        result["timestamp_sec"] = round(timestamp, 2)
        result["timestamp_str"] = f"{int(timestamp // 60):02d}:{timestamp % 60:05.2f}"
        result["face_detected"] = face_detected
        result["face_bbox"] = face_bbox

        frame_results.append(result)
        if result["fake_score"] >= 0.50:
            suspicious_frames.append(result)

    if not frame_results:
        return {
            "verdict": "UNCERTAIN",
            "confidence": 0.0,
            "risk_level": "UNKNOWN",
            "fake_score": 0.0,
            "frame_results": [],
            "suspicious_frames": [],
            "model_name": _model_name or "unknown",
            "device": str(DEVICE),
            "error": "No frames could be analyzed"
        }

    fake_scores = [r["fake_score"] for r in frame_results]
    avg_fake = float(np.mean(fake_scores))
    max_fake = float(np.max(fake_scores))
    p85_fake = float(np.percentile(fake_scores, 85))

    # Balanced temporal aggregation: resistant to single-frame noise, sensitive to sustained AI artifacts
    final_score = 0.65 * avg_fake + 0.35 * p85_fake
    suspicious_ratio = len(suspicious_frames) / max(len(frame_results), 1)
    temporal_metrics = _temporal_consistency_metrics(frame_paths)

    if final_score >= 0.55:
        verdict = "AI-GENERATED"
        risk_level = "HIGH"
    elif final_score >= 0.40:
        verdict = "LIKELY_MANIPULATED"
        risk_level = "MEDIUM"
    elif final_score >= 0.28:
        verdict = "UNCERTAIN"
        risk_level = "LOW"
    else:
        verdict = "LIKELY_REAL"
        risk_level = "LOW"

    # Calibrated confidence in the chosen verdict (never <50% for clear REAL or FAKE)
    confidence = round(max(final_score, 1.0 - final_score) * 100, 1)

    return {
        "verdict": verdict,
        "confidence": confidence,
        "risk_level": risk_level,
        "fake_score": round(final_score, 4),
        "avg_fake_score": round(avg_fake, 4),
        "max_fake_score": round(max_fake, 4),
        "p85_fake_score": round(p85_fake, 4),
        "suspicious_ratio": round(suspicious_ratio, 3),
        "temporal_metrics": temporal_metrics,
        "frames_analyzed": len(frame_results),
        "suspicious_frame_count": len(suspicious_frames),
        "frame_results": frame_results,
        "suspicious_frames": sorted(suspicious_frames, key=lambda x: x["fake_score"], reverse=True)[:10],
        "model_name": _model_name or "unknown",
        "device": str(DEVICE),
    }
