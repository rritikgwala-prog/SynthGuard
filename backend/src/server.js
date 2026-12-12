import express from 'express';
import cors from 'cors';
import helmet from 'helmet';
import morgan from 'morgan';
import multer from 'multer';
import { v4 as uuidv4 } from 'uuid';
import path from 'path';
import axios from 'axios';
import fs from 'fs';
import FormData from 'form-data';
import rateLimit from 'express-rate-limit';
import dotenv from 'dotenv';
import { dbService } from './db/database.js';

dotenv.config({ path: path.join(process.cwd(), '..', '.env') });

const app = express();
const port = process.env.BACKEND_PORT || 3001;
const mlServiceUrl = process.env.ML_SERVICE_URL || 'http://localhost:8001';

const VIDEO_EXTS = new Set(['.mp4', '.mov', '.avi', '.mkv', '.webm']);
const AUDIO_EXTS = new Set(['.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac']);
const IMAGE_EXTS = new Set(['.jpg', '.jpeg', '.png', '.webp']);
const DOC_EXTS = new Set(['.pdf']);

app.use(helmet({ crossOriginResourcePolicy: { policy: 'cross-origin' } }));
app.use(cors());
app.use(express.json());
app.use(morgan('dev'));

const limiter = rateLimit({
  windowMs: Number(process.env.RATE_LIMIT_WINDOW_MS) || 15 * 60 * 1000,
  max: Number(process.env.RATE_LIMIT_MAX) || 10000,
});
app.use('/api', limiter);

const uploadDir = path.join(process.cwd(), 'uploads');
if (!fs.existsSync(uploadDir)) fs.mkdirSync(uploadDir, { recursive: true });

const storage = multer.diskStorage({
  destination: uploadDir,
  filename: (req, file, cb) => {
    cb(null, `${uuidv4()}_${file.originalname}`);
  }
});

const upload = multer({
  storage,
  limits: { fileSize: (Number(process.env.MAX_FILE_SIZE_MB) || 500) * 1024 * 1024 }
});

app.get('/api/health', async (req, res) => {
  try {
    const mlRes = await axios.get(`${mlServiceUrl}/health`, { timeout: 3000 });
    res.json({ status: 'ok', service: 'SynthGuard Backend', ml_service: mlRes.data });
  } catch {
    res.json({ status: 'degraded', service: 'SynthGuard Backend', ml_service: null });
  }
});

app.get('/api/stats', (req, res) => {
  res.json(dbService.getStats());
});

app.post('/api/upload', upload.single('media'), async (req, res) => {
  if (!req.file) return res.status(400).json({ error: 'No file uploaded' });

  const ext = path.extname(req.file.originalname).toLowerCase();
  const mime = (req.file.mimetype || '').toLowerCase();

  let mediaType = null;
  if (mime.startsWith('video/') || VIDEO_EXTS.has(ext)) {
    mediaType = 'video';
  } else if (mime.startsWith('audio/') || AUDIO_EXTS.has(ext)) {
    mediaType = 'audio';
  } else if (mime.startsWith('image/') || IMAGE_EXTS.has(ext)) {
    mediaType = 'image';
  } else if (mime === 'application/pdf' || DOC_EXTS.has(ext)) {
    mediaType = 'document';
  } else {
    fs.unlink(req.file.path, () => {});
    return res.status(400).json({ error: `Unsupported file format: ${ext || mime}` });
  }

  const analysisMode = req.body.mode === 'deep' ? 'deep' : 'standard';
  const id = uuidv4();

  dbService.createAnalysis({
    id,
    filename: req.file.originalname,
    media_type: mediaType,
    analysis_mode: analysisMode,
    status: 'processing'
  });

  const endpointMap = {
    video: '/ml/video/analyze',
    audio: '/ml/audio/analyze',
    image: '/ml/image/analyze',
    document: '/ml/document/analyze'
  };
  const endpoint = endpointMap[mediaType];

  try {
    const formData = new FormData();
    formData.append('file', fs.createReadStream(req.file.path), req.file.originalname);
    formData.append('mode', analysisMode);

    axios.post(`${mlServiceUrl}${endpoint}`, formData, {
      headers: { ...formData.getHeaders() },
      maxBodyLength: Infinity,
      maxContentLength: Infinity,
      timeout: 300000
    }).then(response => {
      dbService.updateAnalysis(id, response.data);
    }).catch(error => {
      const msg = error.response?.data?.detail || error.message;
      console.error('ML Service Error:', msg);
      dbService.failAnalysis(id, msg);
    }).finally(() => {
      fs.unlink(req.file.path, () => {});
    });

    res.json({ id, message: 'Analysis started', media_type: mediaType, mode: analysisMode });
  } catch (error) {
    fs.unlink(req.file.path, () => {});
    dbService.failAnalysis(id, error.message);
    res.status(500).json({ error: error.message });
  }
});

app.get('/api/analysis/:id', (req, res) => {
  const analysis = dbService.getAnalysis(req.params.id);
  if (!analysis) return res.status(404).json({ error: 'Not found' });
  res.json(analysis);
});

app.delete('/api/analysis/:id', (req, res) => {
  const deleted = dbService.deleteAnalysis(req.params.id);
  if (!deleted) return res.status(404).json({ error: 'Not found' });
  res.json({ deleted: true, id: req.params.id });
});

app.get('/api/history', (req, res) => {
  const limit = parseInt(req.query.limit) || 30;
  res.json(dbService.getHistory(limit));
});

app.get('/api/media/*', async (req, res) => {
  const mediaPath = req.params[0];
  try {
    const response = await axios({
      method: 'get',
      url: `${mlServiceUrl}/static/${mediaPath}`,
      responseType: 'stream'
    });
    if (response.headers['content-type']) {
      res.setHeader('Content-Type', response.headers['content-type']);
    }
    response.data.pipe(res);
  } catch {
    res.status(404).send('Media not found');
  }
});

app.listen(port, () => {
  console.log(`Backend listening at http://localhost:${port}`);
});
