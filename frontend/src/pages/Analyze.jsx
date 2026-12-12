import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Upload, FileVideo, FileAudio, Image as ImageIcon, FileText, AlertCircle, Zap, Shield } from 'lucide-react';
import toast, { Toaster } from 'react-hot-toast';

const API_BASE = import.meta.env.VITE_API_URL || `http://${window.location.hostname}:3001`;

const CATEGORIES = [
  { id: 'all', label: 'All Formats', accept: '.mp4,.mov,.avi,.mkv,.webm,.mp3,.wav,.flac,.ogg,.m4a,.aac,.jpg,.jpeg,.png,.webp,.pdf,video/*,audio/*,image/*,application/pdf', hint: 'MP4, MOV, WAV, MP3, JPG, PNG, WebP, PDF (Max 500MB)' },
  { id: 'video', label: 'Video', accept: '.mp4,.mov,.avi,.mkv,.webm,video/*', hint: 'MP4, MOV, MKV, AVI, WebM' },
  { id: 'audio', label: 'Audio', accept: '.mp3,.wav,.flac,.ogg,.m4a,.aac,audio/*', hint: 'MP3, WAV, FLAC, OGG, M4A, AAC' },
  { id: 'image', label: 'Image', accept: '.jpg,.jpeg,.png,.webp,image/*', hint: 'JPG, JPEG, PNG, WebP' },
  { id: 'document', label: 'PDF Document', accept: '.pdf,application/pdf', hint: 'PDF Invoices, Certificates, IDs & Reports' },
];

export default function Analyze() {
  const [file, setFile] = useState(null);
  const [category, setCategory] = useState('all');
  const [mode, setMode] = useState('standard');
  const [isUploading, setIsUploading] = useState(false);
  const navigate = useNavigate();

  const activeCat = CATEGORIES.find(c => c.id === category) || CATEGORIES[0];

  const handleDrop = (e) => {
    e.preventDefault();
    if (e.dataTransfer.files?.length > 0) {
      setFile(e.dataTransfer.files[0]);
    }
  };

  const renderFileIcon = (f) => {
    const name = f?.name?.toLowerCase() || '';
    const type = f?.type?.toLowerCase() || '';
    if (type.includes('pdf') || name.endsWith('.pdf')) return <FileText className="w-12 h-12 text-emerald-400" />;
    if (type.includes('image') || /\.(jpg|jpeg|png|webp)$/.test(name)) return <ImageIcon className="w-12 h-12 text-blue-400" />;
    if (type.includes('video') || /\.(mp4|mov|avi|mkv|webm)$/.test(name)) return <FileVideo className="w-12 h-12 text-purple-400" />;
    return <FileAudio className="w-12 h-12 text-orange-400" />;
  };

  const handleUpload = async () => {
    if (!file) return;

    setIsUploading(true);
    const formData = new FormData();
    formData.append('media', file);
    formData.append('mode', mode);

    try {
      const res = await axios.post(`${API_BASE}/api/upload`, formData);
      toast.success('Upload complete! Scanning...');
      setTimeout(() => navigate(`/results/${res.data.id}`), 500);
    } catch (err) {
      toast.error(err.response?.data?.error || 'Upload failed');
      setIsUploading(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto mt-8">
      <Toaster position="top-right" />
      <h2 className="text-3xl font-bold mb-4 text-white">Analyze Media &amp; Documents</h2>

      {/* Category Selector Tabs */}
      <div className="flex flex-wrap gap-2 mb-6">
        {CATEGORIES.map(c => (
          <button
            key={c.id}
            type="button"
            onClick={() => { setCategory(c.id); setFile(null); }}
            className={`px-3.5 py-1.5 rounded-full text-xs font-medium border transition-colors ${
              category === c.id
                ? 'border-purple-500 bg-purple-500/20 text-white'
                : 'border-[#30363d] text-[#8b949e] hover:text-white'
            }`}
          >
            {c.label}
          </button>
        ))}
      </div>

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
            accept={activeCat.accept}
            onChange={(e) => e.target.files?.[0] && setFile(e.target.files[0])}
          />

          {!file ? (
            <div className="flex flex-col items-center gap-4">
              <Upload className="w-12 h-12 text-[#8b949e]" />
              <div>
                <p className="text-lg font-medium text-white">Drag &amp; drop or click to upload</p>
                <p className="text-sm text-[#8b949e] mt-1">{activeCat.hint}</p>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-4">
              {renderFileIcon(file)}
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
            <p className="text-xs text-[#8b949e] mt-1">Fast forensic &amp; AI consensus check</p>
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
            <p className="text-xs text-[#8b949e] mt-1">Higher frame/window sampling</p>
          </button>
        </div>

        <div className="flex items-center justify-between pt-2">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-[#8b949e]" />
            <span className="text-sm text-[#8b949e]">Analysis takes ~5–30s depending on size</span>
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
