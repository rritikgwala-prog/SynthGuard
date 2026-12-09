import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import {
  ShieldAlert, ShieldCheck, ShieldQuestion, Activity, Cpu,
  FileBox, Clock, BadgeCheck, Sparkles, ArrowLeft
} from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_URL || `http://${window.location.hostname}:3001`;

export default function Results() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const fetchResult = async () => {
      try {
        const res = await axios.get(`${API_BASE}/api/analysis/${id}`);
        setData(res.data);
        setError(null);
      } catch (err) {
        if (err.response?.status !== 429 && !data) {
          setError('Failed to connect to backend.');
        }
      }
    };

    fetchResult();
    const interval = setInterval(() => {
      if (!data || data.status === 'processing') fetchResult();
    }, 2000);

    return () => clearInterval(interval);
  }, [id, data?.status]);

  if (error) return <div className="text-red-500 text-center mt-20">{error}</div>;

  if (!data || data.status === 'processing') {
    return (
      <div className="flex flex-col items-center justify-center mt-32 gap-6">
        <div className="w-16 h-16 border-4 border-purple-500 border-t-transparent rounded-full animate-spin"></div>
        <h3 className="text-xl font-medium text-white">Analyzing Media...</h3>
        <p className="text-[#8b949e]">Running AI detection, C2PA provenance, and forensic attribution on {data?.media_type || 'file'}...</p>
      </div>
    );
  }

  if (data.status === 'failed') {
    return (
      <div className="text-center mt-20 p-10 bg-[#161b22] border border-red-500/50 rounded-xl max-w-xl mx-auto">
        <ShieldAlert className="w-16 h-16 text-red-500 mx-auto mb-4" />
        <h3 className="text-xl font-bold text-white mb-2">Analysis Failed</h3>
        <p className="text-[#8b949e] mb-6">{data.error_msg || 'An unknown error occurred during ML inference.'}</p>
        <Link to="/analyze" className="text-purple-400 hover:underline">Try another file</Link>
      </div>
    );
  }

  const result = data.result_data;
  const isFake = result.verdict === 'AI-GENERATED' || result.verdict === 'LIKELY_MANIPULATED';
  const isUncertain = result.verdict === 'UNCERTAIN';

  const cardTheme = isFake
    ? 'border-red-500/30 bg-red-500/5'
    : isUncertain
      ? 'border-yellow-500/30 bg-yellow-500/5'
      : 'border-green-500/30 bg-green-500/5';

  const badgeTheme = isFake
    ? 'border-red-500/50 bg-red-500/10 text-red-400'
    : isUncertain
      ? 'border-yellow-500/50 bg-yellow-500/10 text-yellow-400'
      : 'border-green-500/50 bg-green-500/10 text-green-400';

  const scoreColor = isFake ? 'text-red-500' : isUncertain ? 'text-yellow-400' : 'text-green-500';
  const c2pa = result.provenance?.c2pa;

  return (
    <div className="space-y-8 animate-in fade-in duration-500">
      <div className="flex items-center justify-between">
        <Link to="/history" className="inline-flex items-center gap-2 text-sm text-[#8b949e] hover:text-white">
          <ArrowLeft className="w-4 h-4" /> Back to History
        </Link>
        <span className="text-xs text-[#8b949e]">Mode: {result.analysis_mode || data.analysis_mode || 'standard'}</span>
      </div>

      {/* Header Verdict Card */}
      <div className={`p-6 border rounded-xl flex flex-wrap gap-4 items-center justify-between shadow-lg ${cardTheme}`}>
        <div className="flex items-center gap-4">
          {isFake ? (
            <ShieldAlert className="w-12 h-12 text-red-500" />
          ) : isUncertain ? (
            <ShieldQuestion className="w-12 h-12 text-yellow-400" />
          ) : (
            <ShieldCheck className="w-12 h-12 text-green-500" />
          )}
          <div>
            <h2 className="text-sm font-medium text-[#8b949e] uppercase tracking-wider mb-1">Final Verdict</h2>
            <div className="text-3xl font-bold text-white flex flex-wrap items-center gap-3">
              {result.verdict.replace('_', ' ')}
              <span className={`text-base font-medium px-3 py-1 rounded-full border ${badgeTheme}`}>
                {Number(result.confidence).toFixed(1)}% Confidence
              </span>
              {c2pa?.ai_disclosure_detected && (
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full border border-purple-500/50 bg-purple-500/15 text-purple-300">
                  <BadgeCheck className="w-3.5 h-3.5" /> C2PA AI Provenance
                </span>
              )}
            </div>
          </div>
        </div>
        <div className="text-right">
          <p className="text-sm text-[#8b949e]">AI Fake Probability</p>
          <p className={`text-4xl font-bold ${scoreColor}`}>
            {(Number(result.fake_score) * 100).toFixed(1)}%
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Col */}
        <div className="space-y-6">
          <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-6">
            <h3 className="flex items-center gap-2 font-semibold text-white mb-4 border-b border-[#30363d] pb-2">
              <Activity className="w-4 h-4 text-purple-400" /> Forensic Evidence
            </h3>
            <ul className="space-y-3 text-sm text-[#c9d1d9]">
              {result.evidence?.map((ev, i) => (
                <li key={i} className="flex gap-2">
                  <span className="text-purple-500">•</span> <span>{ev}</span>
                </li>
              ))}
            </ul>
          </div>

          {result.ai_consensus && (
            <div className="bg-[#161b22] border border-purple-500/30 rounded-xl p-6">
              <h3 className="flex items-center gap-2 font-semibold text-white mb-3 border-b border-[#30363d] pb-2">
                <Sparkles className="w-4 h-4 text-purple-400" /> {result.ai_consensus.provider} Consensus
              </h3>
              <p className="text-sm text-[#c9d1d9] mb-2">{result.ai_consensus.reasoning}</p>
              <p className="text-xs text-[#8b949e]">
                AI Probability: {(result.ai_consensus.ai_probability * 100).toFixed(1)}% ({result.ai_consensus.verdict})
              </p>
            </div>
          )}

          <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-6">
            <h3 className="flex items-center gap-2 font-semibold text-white mb-4 border-b border-[#30363d] pb-2">
              <FileBox className="w-4 h-4 text-blue-400" /> Provenance & Media Info
            </h3>
            <div className="space-y-2 text-sm text-[#8b949e]">
              <p><span className="text-white">Filename:</span> {data.filename}</p>
              <p><span className="text-white">Size:</span> {result.provenance?.file_size_mb} MB</p>
              <p><span className="text-white">Format:</span> {result.provenance?.mime_type}</p>
              {result.media_info && (
                <>
                  <p><span className="text-white">Resolution:</span> {result.media_info.width}×{result.media_info.height} @ {result.media_info.fps} FPS</p>
                  <p><span className="text-white">Duration:</span> {result.media_info.duration_sec}s • Audio: {result.media_info.has_audio ? 'Yes' : 'No'}</p>
                </>
              )}
              {c2pa?.detected_generators?.length > 0 && (
                <p><span className="text-white">C2PA Source:</span> {c2pa.detected_generators.join(', ')}</p>
              )}
              <p className="break-all pt-1"><span className="text-white">SHA-256:</span><br />{result.provenance?.sha256}</p>
            </div>
          </div>

          <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-6">
            <h3 className="flex items-center gap-2 font-semibold text-white mb-4 border-b border-[#30363d] pb-2">
              <Cpu className="w-4 h-4 text-orange-400" /> Model Info
            </h3>
            <div className="space-y-2 text-sm text-[#8b949e]">
              <p><span className="text-white">Architecture:</span> {result.model_name}</p>
              <p><span className="text-white">Hardware:</span> {result.device}</p>
              {result.temporal_metrics && (
                <p><span className="text-white">Temporal Jitter / HF:</span> {result.temporal_metrics.temporal_jitter} / {result.temporal_metrics.high_freq_energy}</p>
              )}
            </div>
          </div>
        </div>

        {/* Right Col: Visualizations */}
        <div className="lg:col-span-2 space-y-6">
          {result.suspicious_timestamps?.length > 0 && (
            <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-5">
              <h3 className="flex items-center gap-2 font-semibold text-white mb-3 text-sm">
                <Clock className="w-4 h-4 text-red-400" /> Flagged Timestamps
              </h3>
              <div className="flex flex-wrap gap-2">
                {result.suspicious_timestamps.map((ts, i) => (
                  <span key={i} className="px-3 py-1 rounded-full text-xs bg-red-500/10 border border-red-500/30 text-red-300">
                    {ts.timestamp_str} ({ts.fake_score}% AI)
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-6 space-y-6">
            <h3 className="font-semibold text-white">Forensic Visualization</h3>

            {result.heatmaps && result.heatmaps.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {result.heatmaps.map((hm, idx) => (
                  <div key={idx} className="space-y-2">
                    <img
                      src={`${API_BASE}/api/media${hm.heatmap.replace('/static', '')}`}
                      alt="Saliency Heatmap"
                      className="w-full rounded border border-purple-500/30"
                    />
                    <div className="flex justify-between text-xs text-[#8b949e]">
                      <span>Time: {hm.timestamp_str}</span>
                      <span className={hm.fake_score >= 0.5 ? 'text-red-400' : 'text-green-400'}>
                        AI Prob: {(hm.fake_score * 100).toFixed(1)}%
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {result.spectrogram_url && (
              <div>
                <h4 className="text-sm font-medium text-white mb-2">
                  {data.media_type === 'video' ? 'Embedded Audio Track Spectrogram' : 'Mel Spectrogram & Waveform Energy Envelope'}
                </h4>
                <img
                  src={`${API_BASE}/api/media${result.spectrogram_url.replace('/static', '')}`}
                  alt="Spectrogram"
                  className="w-full rounded border border-[#30363d]"
                />
              </div>
            )}

            {data.media_type === 'video' && (!result.heatmaps || result.heatmaps.length === 0) && !result.spectrogram_url && (
              <div className="text-center p-10 text-[#8b949e] border border-dashed border-[#30363d] rounded-lg">
                No visualizations generated for this clip.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
