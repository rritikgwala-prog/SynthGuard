<div align="center">

# 🛡️ SYNTHGUARD

### Real-Time Multimodal Deepfake, AI Video & Voice-Clone Forensic Suite

![Status](https://img.shields.io/badge/STATUS-PRODUCTION%20READY-brightgreen?style=for-the-badge)
![Python](https://img.shields.io/badge/FASTAPI%20%2B%20PYTORCH-ML%20ENGINE-3776AB?style=for-the-badge&logo=python&logoColor=white)
![React](https://img.shields.io/badge/REACT%2019%20%2B%20VITE-FRONTEND-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![Node](https://img.shields.io/badge/NODE.JS%20%2B%20EXPRESS-BACKEND-339933?style=for-the-badge&logo=nodedotjs&logoColor=white)
![C2PA](https://img.shields.io/badge/C2PA-CONTENT%20CREDENTIALS-7C3AED?style=for-the-badge)
![License](https://img.shields.io/badge/LICENSE-MIT-22C55E?style=for-the-badge)

**A multi-layered digital media forensics workstation built to detect AI-generated videos (Veo, Sora, Firefly, Runway), face-swap deepfakes, and synthetic voice clones (ElevenLabs, Suno/Udio).**  
*Dual-Model Vision Ensemble • Official AASIST Anti-Spoofing • C2PA Provenance • Transformer Saliency Heatmaps • Multimodal AI Consensus*

</div>

---

## 🧠 Forensic Detection Architecture

Unlike single-model detectors that fail on modern generative video or studio-mastered music, **SynthGuard** combines five independent forensic layers:

1. **Dual-Model Vision Ensemble (`ml-video/detector.py`)**
   - **Scene & Generative AI Detector**: `Ateeqq/ai-vs-human-image-detector` (SigLIP) inspects full frames for synthetic generation artifacts.
   - **Face Deepfake Detector**: OpenCV DNN (`res10_300x300_ssd`) locates faces and passes padded crops to `dima806/deepfake_vs_real_image_detection` (ViT-B/16).
   - **Temporal & Frequency Analysis**: Computes percentile-weighted temporal aggregation (`0.65 * avg + 0.35 * p85`), frame-to-frame luminance jitter, and Laplacian high-frequency energy.

2. **Official AASIST Voice Anti-Spoofing + Music Guard (`ml-audio/detector.py`)**
   - Runs the official `clovaai/aasist` Spectro-Temporal Graph Attention Network (`strict=True` checkpoint loading) on highest-energy 4s speech windows.
   - Includes a **Music-vs-Speech Guard** (`librosa` HPSS percussive ratio & spectral rolloff) so authentic human songs are never falsely flagged by speech-only models.
   - Generates dark-themed **Mel Spectrogram + RMS Energy Waveform** plots highlighting suspicious regions.

3. **C2PA Content Credentials & Chain-of-Custody (`ml-common/provenance.py`)**
   - Computes cryptographic **SHA-256** hashes and validates magic-byte MIME signatures.
   - Inspects **JUMBF / C2PA manifests** (`trainedAlgorithmicMedia`, Google SynthID, Adobe Firefly, ElevenLabs, OpenAI) embedded inside media containers.

4. **Pixel-Level Transformer Saliency (`ml-video/gradcam.py`)**
   - Computes real PyTorch input-gradient saliency maps (`COLORMAP_JET` overlays + suspicious region crops) showing the exact pixels influencing the AI probability score.

5. **Multimodal AI Consensus (`ml-common/ai_consensus.py`)**
   - Optional second-opinion reasoning via **Mesh AI** (`MESH_API_KEY`, e.g., `google/gemini-3-flash-preview`) or **Google Gemini API** (`GEMINI_API_KEY`) to inspect temporal physics, lip-sync, and studio music authenticity even when C2PA metadata is stripped.

---

## ⚡ Core Engineering & Stack

| Layer | Technology | Port | Responsibility |
| :--- | :--- | :--- | :--- |
| **Frontend** | React 19, Vite, Tailwind CSS v4, Lucide | `5173` | Dashboard, Scan Mode Toggle (`Standard` / `Deep`), Saliency & Spectrogram Viewer, History |
| **API Gateway** | Node.js, Express, Multer, Rate Limit | `3001` | File validation, async ML orchestration, media proxy (`/api/media/*`), JSON persistence |
| **ML Engine** | FastAPI, PyTorch, Transformers, FFmpeg, Librosa | `8001` | Frame/audio extraction, C2PA inspection, Vision/Audio inference, Saliency & Consensus |

---

## 🚀 Quick Start

### 1. Prerequisites
- **Python 3.10+** (`fastapi`, `uvicorn`, `torch`, `torchvision`, `transformers`, `timm`, `opencv-python`, `librosa`, `soundfile`, `matplotlib`, `aiofiles`, `python-dotenv`, `httpx`)
- **Node.js 18+**
- **FFmpeg & FFprobe** on `PATH` (or configured in `.env`)

### 2. Configure Environment
```powershell
copy .env.example .env
# Optional: Add MESH_API_KEY or GEMINI_API_KEY in .env for Multimodal AI Consensus
```

### 3. Install & Launch
```powershell
# Backend
cd backend
npm install

# Frontend
cd ..\frontend
npm install

# One-click launch all 3 services (Windows PowerShell)
cd ..
.\scripts\start.ps1
```

Open **http://localhost:5173** in your browser.

---

## 👥 Authors & Provenance

**SynthGuard** was originally built at the **Indore Hackathon (August 2026)** and is led and maintained by **Ritik Gwala**.

- **Ritik Gwala** ([@rritikgwala-prog](https://github.com/rritikgwala-prog)) — Lead Author, Architecture, Multimodal AI, C2PA Forensics & Full-Stack Integration
- **Kanishk Sharma** — Co-Creator (Indore Hackathon)
- **Devendra Baraniya** — Co-Creator (Indore Hackathon)
- **Chetan Rathore** — Co-Creator (Indore Hackathon)

Licensed under the [MIT License](LICENSE). See [AUTHORS.md](AUTHORS.md) for full attribution.
