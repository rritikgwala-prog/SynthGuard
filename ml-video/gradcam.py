"""
SynthGuard Forensic Saliency & GradCAM Explainability Module
==============================================================
Generates real pixel-level attribution heatmaps:
  1. For HuggingFace ViT / SigLIP models: Input-Gradient Saliency Map
  2. For CNN (EfficientNet) models: GradCAM via pytorch_grad_cam (if installed) or Gradient Saliency
  3. Fallback bounding highlight only if gradient attribution fails
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ml-common'))

import cv2
import numpy as np
import torch
from PIL import Image
from pathlib import Path
from torchvision import transforms
import logging

logger = logging.getLogger(__name__)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406],
                         std=[0.229, 0.224, 0.225])
])


def _get_target_layer(model):
    if hasattr(model, 'conv_head'):
        return model.conv_head
    if hasattr(model, 'features'):
        return model.features[-1]
    last_conv = None
    for module in model.modules():
        if isinstance(module, torch.nn.Conv2d):
            last_conv = module
    return last_conv


def _save_saliency_outputs(
    frame_bgr: np.ndarray,
    saliency_2d: np.ndarray,
    orig_path: str,
    heat_path: str,
    evid_path: str,
    face_bbox: tuple = None,
) -> float:
    h, w = frame_bgr.shape[:2]
    sal_resized = cv2.resize(saliency_2d.astype(np.float32), (w, h))
    sal_resized = cv2.GaussianBlur(sal_resized, (21, 21), 0)
    sal_min, sal_max = float(sal_resized.min()), float(sal_resized.max())
    if sal_max > sal_min:
        sal_norm = (sal_resized - sal_min) / (sal_max - sal_min)
    else:
        sal_norm = np.zeros_like(sal_resized)

    heatmap_color = cv2.applyColorMap((sal_norm * 255).astype(np.uint8), cv2.COLORMAP_JET)
    overlay = cv2.addWeighted(frame_bgr, 0.55, heatmap_color, 0.45, 0)

    if face_bbox:
        fx, fy, fw, fh = face_bbox
        cv2.rectangle(overlay, (fx, fy), (fx + fw, fy + fh), (255, 255, 255), 2)

    cv2.imwrite(orig_path, frame_bgr)
    cv2.imwrite(heat_path, overlay)

    # Crop highest-activation region (or face bbox) for evidence
    if face_bbox:
        fx, fy, fw, fh = face_bbox
        evidence_crop = frame_bgr[fy:fy + fh, fx:fx + fw]
    else:
        thresh = (sal_norm > 0.6).astype(np.uint8)
        coords = cv2.findNonZero(thresh)
        if coords is not None:
            rx, ry, rw, rh = cv2.boundingRect(coords)
            evidence_crop = frame_bgr[ry:ry + rh, rx:rx + rw]
        else:
            evidence_crop = frame_bgr

    cv2.imwrite(evid_path, evidence_crop if evidence_crop.size > 0 else frame_bgr)
    return float(np.mean(sal_norm))


def generate_transformer_saliency(
    model,
    processor,
    frame_bgr: np.ndarray,
    output_dir: str,
    frame_name: str = "frame",
    ai_class_idx: int = 0,
    face_bbox: tuple = None,
) -> dict:
    """
    Compute real gradient-based pixel saliency on a HuggingFace ViT/SigLIP model
    for the AI/Fake class logit.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    orig_path = str(Path(output_dir) / f"{frame_name}_original.jpg")
    heat_path = str(Path(output_dir) / f"{frame_name}_heatmap.jpg")
    evid_path = str(Path(output_dir) / f"{frame_name}_evidence.jpg")

    try:
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)
        inputs = processor(images=pil_img, return_tensors="pt")
        pixel_values = inputs["pixel_values"].to(DEVICE).clone().detach().requires_grad_(True)

        model.zero_grad()
        outputs = model(pixel_values=pixel_values)
        target_logit = outputs.logits[0, ai_class_idx]
        target_logit.backward()

        grad = pixel_values.grad.detach().abs()[0]  # (C, H, W)
        saliency = grad.max(dim=0)[0].cpu().numpy()  # (H, W)
        cam_score = _save_saliency_outputs(
            frame_bgr, saliency, orig_path, heat_path, evid_path, face_bbox=face_bbox
        )
        note = "Transformer input-gradient saliency map showing pixels most influential to the AI/Fake score."
    except Exception as e:
        logger.warning(f"Transformer saliency failed: {e}. Using fallback highlight.")
        cv2.imwrite(orig_path, frame_bgr)
        _fallback_heatmap(frame_bgr, heat_path, evid_path, face_bbox)
        cam_score = 0.0
        note = "Fallback region highlight visualization."

    return {
        "original": orig_path,
        "heatmap": heat_path,
        "evidence": evid_path,
        "cam_score": round(cam_score, 4),
        "note": note,
    }


def generate_gradcam(
    model,
    frame_bgr: np.ndarray,
    output_dir: str,
    frame_name: str = "frame",
    face_bbox: tuple = None
) -> dict:
    """Generate GradCAM (or gradient saliency fallback) for CNN models."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    orig_path = str(Path(output_dir) / f"{frame_name}_original.jpg")
    heat_path = str(Path(output_dir) / f"{frame_name}_heatmap.jpg")
    evid_path = str(Path(output_dir) / f"{frame_name}_evidence.jpg")
    cv2.imwrite(orig_path, frame_bgr)

    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)
    input_tensor = TRANSFORM(pil_img).unsqueeze(0).to(DEVICE)

    try:
        from pytorch_grad_cam import GradCAM
        from pytorch_grad_cam.utils.image import show_cam_on_image
        from pytorch_grad_cam.utils.model_targets import ClassifierOutputTarget

        target_layer = _get_target_layer(model)
        if target_layer is None:
            raise ValueError("Could not find target layer for GradCAM")

        rgb_resized = cv2.resize(rgb, (224, 224)).astype(np.float32) / 255.0
        with GradCAM(model=model, target_layers=[target_layer]) as cam:
            grayscale_cam = cam(input_tensor=input_tensor, targets=[ClassifierOutputTarget(1)])[0]

        cam_image = show_cam_on_image(rgb_resized, grayscale_cam, use_rgb=True)
        cam_bgr = cv2.cvtColor(cam_image, cv2.COLOR_RGB2BGR)
        h, w = frame_bgr.shape[:2]
        cv2.imwrite(heat_path, cv2.resize(cam_bgr, (w, h)))
        cam_score = float(np.mean(grayscale_cam))
        cv2.imwrite(evid_path, frame_bgr)
    except Exception:
        # Pure PyTorch input-gradient saliency fallback (requires no extra package)
        try:
            x = input_tensor.clone().detach().requires_grad_(True)
            model.zero_grad()
            logits = model(x)
            logits[0, 1].backward()
            sal = x.grad.detach().abs()[0].max(dim=0)[0].cpu().numpy()
            cam_score = _save_saliency_outputs(
                frame_bgr, sal, orig_path, heat_path, evid_path, face_bbox=face_bbox
            )
        except Exception as e:
            logger.warning(f"GradCAM & saliency failed: {e}")
            cam_score = 0.0
            _fallback_heatmap(frame_bgr, heat_path, evid_path, face_bbox)

    return {
        "original": orig_path,
        "heatmap": heat_path,
        "evidence": evid_path,
        "cam_score": round(cam_score, 4),
        "note": "Model attention / evidence visualization. Does not mathematically prove manipulation."
    }


def _fallback_heatmap(frame_bgr, heat_path, evid_path, face_bbox=None):
    overlay = frame_bgr.copy()
    h, w = frame_bgr.shape[:2]

    if face_bbox:
        x, y, fw, fh = face_bbox
        cv2.rectangle(overlay, (x, y), (x + fw, y + fh), (0, 0, 255), 3)
        cv2.putText(overlay, "Suspicious Region", (x, max(20, y - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        evidence = frame_bgr[y:y + fh, x:x + fw]
    else:
        cx, cy = w // 2, h // 2
        cv2.ellipse(overlay, (cx, cy), (w // 4, h // 4), 0, 0, 360, (0, 0, 255), 3)
        evidence = frame_bgr[h // 4:3 * h // 4, w // 4:3 * w // 4]

    heatmap = cv2.addWeighted(frame_bgr, 0.7, overlay, 0.3, 0)
    cv2.imwrite(heat_path, heatmap)
    cv2.imwrite(evid_path, evidence if evidence.size > 0 else frame_bgr)
