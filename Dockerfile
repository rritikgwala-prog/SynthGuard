FROM python:3.11-slim

# Install system dependencies: ffmpeg, nodejs, npm
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    libgl1 \
    libglib2.0-0 \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python ML dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Node backend dependencies
COPY backend/package*.json ./backend/
RUN cd backend && npm ci --omit=dev

# Copy application source
COPY ml_service ./ml_service
COPY ml-video ./ml-video
COPY ml-audio ./ml-audio
COPY ml-common ./ml-common
COPY models/face_detector ./models/face_detector
COPY backend ./backend

# Storage directories
RUN mkdir -p /app/storage/uploads /app/storage/frames /app/storage/heatmaps /app/storage/spectrograms /app/storage/audio /app/backend/uploads

ENV FFMPEG_PATH=ffmpeg
ENV FFPROBE_PATH=ffprobe
ENV ML_SERVICE_PORT=8001
ENV ML_SERVICE_URL=http://127.0.0.1:8001
ENV BACKEND_PORT=7860
ENV CLOUD_LIGHTWEIGHT=true

EXPOSE 7860

# Start ML Service (with auto-restart) + Node Backend
CMD sh -c "cd /app/ml_service && (while true; do python main.py; sleep 2; done) & cd /app/backend && BACKEND_PORT=${PORT:-7860} node src/server.js"
