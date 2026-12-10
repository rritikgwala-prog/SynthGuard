import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { Upload, Activity, Lock, Cpu, ShieldCheck, ShieldAlert, Radio } from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_URL || `http://${window.location.hostname}:3001`;

export default function Dashboard() {
  const [stats, setStats] = useState(null);
  const [health, setHealth] = useState(null);

  useEffect(() => {
    axios.get(`${API_BASE}/api/stats`, { timeout: 45000 }).then(r => setStats(r.data)).catch(() => {});
    axios.get(`${API_BASE}/api/health`, { timeout: 45000 }).then(r => setHealth(r.data)).catch(() => {});
  }, []);

  const mlOk = health?.ml_service?.status === 'ok';

  return (
    <div className="space-y-12">
      {/* Hero Section */}
      <section className="text-center mt-8">
        <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-[#30363d] bg-[#161b22] text-xs text-[#8b949e] mb-6">
          <Radio className={`w-3.5 h-3.5 ${mlOk ? 'text-green-400' : 'text-yellow-400'}`} />
          <span>
            {mlOk
              ? `ML Engine Online (${health.ml_service.gpu})${health.ml_service.gemini_consensus_enabled ? ' • AI Consensus Active' : ''}`
              : 'Connecting to SynthGuard ML Engine...'}
          </span>
        </div>

        <h1 className="text-5xl font-extrabold text-white mb-6 tracking-tight">
          Detect Deepfakes <span className="text-transparent bg-clip-text bg-gradient-to-r from-purple-400 to-red-500">in Real-Time</span>
        </h1>
        <p className="text-xl text-[#8b949e] max-w-2xl mx-auto mb-10">
          Multimodal forensic analysis for video and audio. Combines SigLIP + ViT ensembles, AASIST voice anti-spoofing, and C2PA Content Credentials.
        </p>
        <Link
          to="/analyze"
          className="inline-flex items-center gap-2 bg-white text-black px-8 py-4 rounded-full font-bold hover:bg-gray-200 transition-transform hover:scale-105 shadow-[0_0_30px_rgba(255,255,255,0.2)]"
        >
          <Upload className="w-5 h-5" /> Start Analysis
        </Link>
      </section>

      {/* Live Stats Strip */}
      {stats && (
        <section className="grid grid-cols-3 gap-4 max-w-3xl mx-auto">
          <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-4 text-center">
            <p className="text-2xl font-bold text-white">{stats.total}</p>
            <p className="text-xs text-[#8b949e] mt-1">Total Scans</p>
          </div>
          <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-4 text-center">
            <p className="text-2xl font-bold text-red-400 flex items-center justify-center gap-1.5">
              <ShieldAlert className="w-5 h-5" /> {stats.flagged}
            </p>
            <p className="text-xs text-[#8b949e] mt-1">AI / Manipulated</p>
          </div>
          <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-4 text-center">
            <p className="text-2xl font-bold text-green-400 flex items-center justify-center gap-1.5">
              <ShieldCheck className="w-5 h-5" /> {stats.real}
            </p>
            <p className="text-xs text-[#8b949e] mt-1">Verified Real</p>
          </div>
        </section>
      )}

      {/* Features Grid */}
      <section className="grid md:grid-cols-3 gap-6 pt-4">
        <div className="bg-[#161b22] border border-[#30363d] p-6 rounded-2xl hover:border-purple-500/50 transition-colors">
          <div className="w-12 h-12 bg-purple-500/10 rounded-xl flex items-center justify-center mb-4">
            <Cpu className="text-purple-400 w-6 h-6" />
          </div>
          <h3 className="text-lg font-bold text-white mb-2">Multi-Model AI</h3>
          <p className="text-[#8b949e] text-sm leading-relaxed">
            Combines SigLIP AI-vs-Human scene detection, ViT face deepfake detection, and multi-window AASIST audio spoofing analysis.
          </p>
        </div>

        <div className="bg-[#161b22] border border-[#30363d] p-6 rounded-2xl hover:border-red-500/50 transition-colors">
          <div className="w-12 h-12 bg-red-500/10 rounded-xl flex items-center justify-center mb-4">
            <Activity className="text-red-400 w-6 h-6" />
          </div>
          <h3 className="text-lg font-bold text-white mb-2">Forensic Saliency & Spectrograms</h3>
          <p className="text-[#8b949e] text-sm leading-relaxed">
            Generates pixel-level transformer gradient saliency maps and Mel spectrograms for both audio files and video audio tracks.
          </p>
        </div>

        <div className="bg-[#161b22] border border-[#30363d] p-6 rounded-2xl hover:border-blue-500/50 transition-colors">
          <div className="w-12 h-12 bg-blue-500/10 rounded-xl flex items-center justify-center mb-4">
            <Lock className="text-blue-400 w-6 h-6" />
          </div>
          <h3 className="text-lg font-bold text-white mb-2">C2PA & Content Provenance</h3>
          <p className="text-[#8b949e] text-sm leading-relaxed">
            Inspects C2PA Content Credentials (SynthID, Firefly, ElevenLabs), computes SHA-256 hashes, and validates MIME magic bytes.
          </p>
        </div>
      </section>
    </div>
  );
}
