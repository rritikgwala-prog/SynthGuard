import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Upload, FileVideo, FileAudio, AlertCircle, Zap, Shield } from 'lucide-react';
import toast, { Toaster } from 'react-hot-toast';

const API_BASE = import.meta.env.VITE_API_URL || `http://${window.location.hostname}:3001`;

export default function Analyze() {
  const [file, setFile] = useState(null);
  const [mode, setMode] = useState('standard');
  const [isUploading, setIsUploading] = useState(false);
  const navigate = useNavigate();

  const handleDrop = (e) => {
    e.preventDefault();
    if (e.dataTransfer.files?.length > 0) {
      setFile(e.dataTransfer.files[0]);
    }
  };

  const isVideoFile = (f) => {
    if (!f) return false;
    if (f.type?.includes('video')) return true;
    return /\.(mp4|mov|avi|mkv|webm)$/i.test(f.name);
  };

  const handleUpload = async () => {
    if (!file) return;

    setIsUploading(true);
    const formData = new FormData();
    formData.append('media', file);
    formData.append('mode', mode);

    try {
      const res = await axios.post(`${API_BASE}/api/upload`, formData);
      toast.success('Upload complete! Analyzing...');
      setTimeout(() => navigate(`/results/${res.data.id}`), 700);
    } catch (err) {
      toast.error(err.response?.data?.error || 'Upload failed');
      setIsUploading(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto mt-10">
      <Toaster position="top-right" />
      <h2 className="text-3xl font-bold mb-6 text-white">Analyze Media</h2>

      <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-8 shadow-xl space-y-6">
        <div
          className={`border-2 border-dashed rounded-lg p-12 text-center transition-colors cursor-pointer
            ${file ? 'border-purple-500 bg-purple-500/10' : 'border-[#30363d] hover:border-[#8b949e]'}`}
          onDragOver={(e) => e.preventDefault()}
          onDrop={handleDrop}
          onClick={() => document.getElementById('fileUpload').click()}
        >
          <input
            type="file"
            id="fileUpload"
            className="hidden"
            accept=".mp4,.mov,.avi,.mkv,.webm,.mp3,.wav,.flac,.ogg,.m4a,.aac,video/*,audio/*"
            onChange={(e) => e.target.files?.[0] && setFile(e.target.files[0])}
          />

          {!file ? (
            <div className="flex flex-col items-center gap-4">
              <Upload className="w-12 h-12 text-[#8b949e]" />
              <div>
                <p className="text-lg font-medium text-white">Drag & drop or click to upload</p>
                <p className="text-sm text-[#8b949e] mt-1">Supports MP4, MOV, MKV, AVI, WebM, WAV, MP3, FLAC, OGG, M4A (Max 500MB)</p>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-4">
              {isVideoFile(file) ? (
                <FileVideo className="w-12 h-12 text-purple-400" />
              ) : (
                <FileAudio className="w-12 h-12 text-purple-400" />
              )}
              <div>
                <p className="text-lg font-medium text-white">{file.name}</p>
                <p className="text-sm text-[#8b949e] mt-1">{(file.size / (1024 * 1024)).toFixed(2)} MB</p>
              </div>
            </div>
          )}
        </div>

        {/* Scan Mode Selector */}
        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={() => setMode('standard')}
            className={`p-3 rounded-lg border text-left transition-colors ${
              mode === 'standard'
                ? 'border-purple-500 bg-purple-500/10 text-white'
                : 'border-[#30363d] text-[#8b949e] hover:border-[#8b949e]'
            }`}
          >
            <div className="flex items-center gap-2 font-medium text-sm">
              <Zap className="w-4 h-4 text-purple-400" /> Standard Scan
            </div>
            <p className="text-xs text-[#8b949e] mt-1">Fast 1 FPS check + audio & C2PA scan</p>
          </button>

          <button
            type="button"
            onClick={() => setMode('deep')}
            className={`p-3 rounded-lg border text-left transition-colors ${
              mode === 'deep'
                ? 'border-purple-500 bg-purple-500/10 text-white'
                : 'border-[#30363d] text-[#8b949e] hover:border-[#8b949e]'
            }`}
          >
            <div className="flex items-center gap-2 font-medium text-sm">
              <Shield className="w-4 h-4 text-blue-400" /> Deep Forensic Scan
            </div>
            <p className="text-xs text-[#8b949e] mt-1">Higher 2 FPS sampling (up to 45 frames)</p>
          </button>
        </div>

        <div className="flex items-center justify-between pt-2">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-[#8b949e]" />
            <span className="text-sm text-[#8b949e]">Analysis takes ~5-30s depending on length</span>
          </div>
          <button
            onClick={handleUpload}
            disabled={!file || isUploading}
            className={`px-6 py-2.5 rounded-lg font-medium transition-all
              ${!file || isUploading
                ? 'bg-[#30363d] text-[#8b949e] cursor-not-allowed'
                : 'bg-purple-600 hover:bg-purple-500 text-white shadow-[0_0_15px_rgba(124,58,237,0.4)]'}`}
          >
            {isUploading ? 'Uploading...' : 'Start Analysis'}
          </button>
        </div>
      </div>
    </div>
  );
}
