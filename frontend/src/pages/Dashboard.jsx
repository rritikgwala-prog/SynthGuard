import { lazy, Suspense, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
const Hero3D = lazy(() => import('../components/Hero3D'));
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
      <section className="grid lg:grid-cols-2 gap-8 items-center mt-4">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-[#1c2a3a] bg-[#0a121d] text-xs text-[#6B7A8E] mb-6">
            <Radio className={`w-3.5 h-3.5 ${mlOk ? 'text-[#7FE3FF]' : 'text-yellow-400'}`} />
            <span>
              {mlOk
                ? `ML engine online (${health.ml_service.gpu})${health.ml_service.gemini_consensus_enabled ? ' · AI consensus on' : ''}`
                : 'Connecting to the ML engine...'}
            </span>
          </div>
          <h1 className="text-4xl sm:text-5xl font-semibold text-[#E7EDF5] mb-5 leading-[1.1] tracking-tight">
            Check whether a video, voice or image is real before you trust it.
          </h1>
          <p className="text-lg text-[#8a98ab] max-w-xl mb-8 leading-relaxed">
            Upload a file. SynthGuard scans its frames, audio and file credentials, then shows you exactly where it found signs of AI generation.
          </p>
          <Link
            to="/analyze"
            className="inline-flex items-center gap-2 bg-[#7FE3FF] text-[#060A12] px-7 py-3.5 rounded-full font-semibold hover:bg-[#a5ecff] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7FE3FF] transition-colors"
          >
            <Upload className="w-5 h-5" /> Analyze a file
          </Link>
        </div>
        <div className="relative h-[340px] sm:h-[460px] rounded-3xl border border-[#1c2a3a] bg-[radial-gradient(ellipse_at_center,#0c1a2b_0%,#060A12_70%)] overflow-hidden">
          <Suspense fallback={null}><Hero3D className="absolute inset-0" /></Suspense>
          <div className="absolute left-4 bottom-4 flex items-center gap-4 text-xs text-[#8a98ab]">
            <span className="flex items-center gap-1.5"><i className="w-2 h-2 rounded-full bg-[#7FE3FF] inline-block" /> Clean region</span>
            <span className="flex items-center gap-1.5"><i className="w-2 h-2 rounded-full bg-[#FF4D5E] inline-block" /> Flagged as synthetic</span>
          </div>
        </div>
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
