import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { jsPDF } from 'jspdf';
import {
  ShieldAlert, ShieldCheck, ShieldQuestion, Activity, Cpu,
  FileBox, Clock, BadgeCheck, Sparkles, ArrowLeft, Download, FileText
} from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_URL || `http://${window.location.hostname}:3001`;

function ForensicLaserScanner({ mediaType }) {
  return (
    <div className="flex flex-col items-center justify-center mt-14 gap-6">
      <div className="relative w-64 h-64 rounded-2xl border border-emerald-500/40 bg-[#0b1318] overflow-hidden shadow-[0_0_40px_rgba(16,185,129,0.18)] flex items-center justify-center">
        {/* Forensic Grid Pattern */}
        <div
          className="absolute inset-0 opacity-30"
          style={{
            backgroundImage:
              'linear-gradient(to right, rgba(16,185,129,0.28) 1px, transparent 1px), linear-gradient(to bottom, rgba(16,185,129,0.28) 1px, transparent 1px)',
            backgroundSize: '22px 22px',
          }}
        />
        {/* Corner Brackets */}
        <div className="absolute top-3 left-3 w-5 h-5 border-t-2 border-l-2 border-emerald-400" />
        <div className="absolute top-3 right-3 w-5 h-5 border-t-2 border-r-2 border-emerald-400" />
        <div className="absolute bottom-3 left-3 w-5 h-5 border-b-2 border-l-2 border-emerald-400" />
        <div className="absolute bottom-3 right-3 w-5 h-5 border-b-2 border-r-2 border-emerald-400" />

        {/* Document / Media Wireframe Icon */}
        <div className="relative z-10 flex flex-col items-center gap-2 text-emerald-400/80">
          <div className="w-20 h-24 rounded-lg border border-emerald-400/50 bg-emerald-500/5 p-3 flex flex-col justify-between">
            <div className="h-2 w-10 bg-emerald-400/50 rounded" />
            <div className="space-y-1.5">
              <div className="h-1.5 w-full bg-emerald-400/30 rounded" />
              <div className="h-1.5 w-5/6 bg-emerald-400/30 rounded" />
              <div className="h-1.5 w-4/6 bg-emerald-400/30 rounded" />
            </div>
            <div className="h-3 w-8 border border-emerald-400/40 rounded-sm self-end" />
          </div>
          <span className="text-[10px] tracking-[0.2em] uppercase text-emerald-300/80">
            Forensic Grid Scan
          </span>
        </div>

        {/* Sweeping Green Laser Beam */}
        <div className="animate-laser-scan absolute left-0 right-0 h-0.5 bg-emerald-400 shadow-[0_0_16px_4px_rgba(52,211,153,0.9)] z-20" />
      </div>

      <div className="text-center space-y-1">
        <h3 className="text-xl font-semibold text-white">Scanning {mediaType || 'Media'}...</h3>
        <p className="text-sm text-[#8b949e]">
          Running C2PA provenance, structural forensics, and AI consensus...
        </p>
      </div>
    </div>
  );
}

export default function Results() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [isExporting, setIsExporting] = useState(false);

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

  const loadImageAsDataUrl = async (url) => {
    try {
      const resp = await fetch(url, { mode: 'cors' });
      if (!resp.ok) return null;
      const blob = await resp.blob();
      return await new Promise((resolve) => {
        const img = new Image();
        img.crossOrigin = 'anonymous';
        img.onload = () => {
          const canvas = document.createElement('canvas');
          const maxW = 900;
          const scale = img.width > maxW ? maxW / img.width : 1;
          canvas.width = Math.round(img.width * scale);
          canvas.height = Math.round(img.height * scale);
          const ctx = canvas.getContext('2d');
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          resolve({
            dataUrl: canvas.toDataURL('image/jpeg', 0.88),
            w: canvas.width,
            h: canvas.height,
          });
          URL.revokeObjectURL(img.src);
        };
        img.onerror = () => resolve(null);
        img.src = URL.createObjectURL(blob);
      });
    } catch {
      return null;
    }
  };

  const handleDownloadPdfReport = async () => {
    if (!data?.result_data || isExporting) return;
    setIsExporting(true);
    try {
      const result = data.result_data;
      const doc = new jsPDF({ unit: 'pt', format: 'a4' });
      const pageW = doc.internal.pageSize.getWidth();
      const pageH = doc.internal.pageSize.getHeight();
      const margin = 38;
      const contentW = pageW - margin * 2;
      let y = 0;

      const drawFooter = (pageNum, totalPages) => {
        doc.setDrawColor(226, 232, 240);
        doc.line(margin, pageH - 36, pageW - margin, pageH - 36);
        doc.setFont('helvetica', 'normal');
        doc.setFontSize(8);
        doc.setTextColor(100, 116, 139);
        doc.text(
          'SynthGuard Digital Forensics Lab  •  Lead Author: Ritik Gwala | Team: Kanishk Sharma, Devendra Baraniya, Chetan Rathore',
          margin,
          pageH - 22
        );
        doc.text(`Page ${pageNum} of ${totalPages}`, pageW - margin, pageH - 22, { align: 'right' });
      };

      const ensureSpace = (needed) => {
        if (y + needed > pageH - 52) {
          doc.addPage();
          y = 44;
        }
      };

      const addSectionTitle = (title) => {
        ensureSpace(28);
        doc.setFillColor(241, 245, 249);
        doc.roundedRect(margin, y, contentW, 20, 3, 3, 'F');
        doc.setFont('helvetica', 'bold');
        doc.setFontSize(9.5);
        doc.setTextColor(88, 28, 135);
        doc.text(title, margin + 8, y + 13.5);
        y += 28;
      };

      const addText = (text, size = 9.5, bold = false, color = [30, 41, 59], xOffset = 0, maxW = contentW) => {
        doc.setFont('helvetica', bold ? 'bold' : 'normal');
        doc.setFontSize(size);
        doc.setTextColor(...color);
        const lines = doc.splitTextToSize(String(text || ''), maxW - xOffset);
        ensureSpace(lines.length * (size + 3.5) + 4);
        doc.text(lines, margin + xOffset, y);
        y += lines.length * (size + 3.5) + 4;
      };

      // ── Page 1: Official Lab Header ──────────────────────────────────────
      doc.setFillColor(13, 17, 23);
      doc.rect(0, 0, pageW, 82, 'F');
      doc.setFillColor(124, 58, 237);
      doc.rect(0, 82, pageW, 3, 'F');

      doc.setFont('helvetica', 'bold');
      doc.setFontSize(18);
      doc.setTextColor(255, 255, 255);
      doc.text('SYNTHGUARD FORENSIC ANALYSIS REPORT', margin, 36);

      doc.setFont('helvetica', 'normal');
      doc.setFontSize(8.5);
      doc.setTextColor(148, 163, 184);
      doc.text(`Case / Analysis ID: ${data.id}`, margin, 54);
      doc.text(`Generated: ${new Date().toLocaleString()}   |   Mode: ${(result.analysis_mode || data.analysis_mode || 'standard').toUpperCase()}`, margin, 67);

      doc.setFillColor(30, 41, 59);
      doc.roundedRect(pageW - margin - 108, 24, 108, 24, 4, 4, 'F');
      doc.setFont('helvetica', 'bold');
      doc.setFontSize(8);
      doc.setTextColor(52, 211, 153);
      doc.text('VERIFIED DOSSIER', pageW - margin - 54, 39, { align: 'center' });

      y = 104;

      // ── Verdict Hero Card ────────────────────────────────────────────────
      const isFakeVerdict = result.verdict === 'AI-GENERATED' || result.verdict === 'LIKELY_MANIPULATED';
      const isUncertainVerdict = result.verdict === 'UNCERTAIN';
      const accent = isFakeVerdict ? [220, 38, 38] : isUncertainVerdict ? [202, 138, 4] : [22, 163, 74];
      const tint = isFakeVerdict ? [254, 242, 242] : isUncertainVerdict ? [254, 252, 232] : [240, 253, 244];

      doc.setFillColor(...tint);
      doc.setDrawColor(...accent);
      doc.setLineWidth(1.2);
      doc.roundedRect(margin, y, contentW, 74, 6, 6, 'FD');

      doc.setFont('helvetica', 'bold');
      doc.setFontSize(8.5);
      doc.setTextColor(100, 116, 139);
      doc.text('FINAL FORENSIC VERDICT', margin + 14, y + 18);

      doc.setFontSize(20);
      doc.setTextColor(...accent);
      doc.text(result.verdict.replace('_', ' '), margin + 14, y + 40);

      doc.setFontSize(9.5);
      doc.setTextColor(30, 41, 59);
      doc.text(
        `Confidence: ${Number(result.confidence).toFixed(1)}%   •   Risk Level: ${result.risk_level}   •   Media: ${data.media_type.toUpperCase()}`,
        margin + 14,
        y + 58
      );

      // Score Gauge on Right
      const fakePct = Math.round(Number(result.fake_score) * 1000) / 10;
      doc.setFont('helvetica', 'bold');
      doc.setFontSize(8.5);
      doc.setTextColor(100, 116, 139);
      doc.text('AI / TAMPER PROBABILITY', pageW - margin - 14, y + 18, { align: 'right' });

      doc.setFontSize(22);
      doc.setTextColor(...accent);
      doc.text(`${fakePct.toFixed(1)}%`, pageW - margin - 14, y + 42, { align: 'right' });

      // Progress bar
      const barW = 130;
      const barX = pageW - margin - 14 - barW;
      doc.setFillColor(226, 232, 240);
      doc.roundedRect(barX, y + 51, barW, 7, 3, 3, 'F');
      doc.setFillColor(...accent);
      doc.roundedRect(barX, y + 51, Math.max(4, (barW * Math.min(100, fakePct)) / 100), 7, 3, 3, 'F');

      y += 92;

      // ── Chain of Custody & Provenance ────────────────────────────────────
      addSectionTitle('1. CHAIN OF CUSTODY & FILE PROVENANCE');
      addText(`Filename: ${data.filename}`, 9.5, true);
      addText(`MIME Format: ${result.provenance?.mime_type || 'N/A'}   |   File Size: ${result.provenance?.file_size_mb || 'N/A'} MB   |   Engine: ${result.model_name}`, 9);
      addText(`SHA-256 Digest: ${result.provenance?.sha256 || 'N/A'}`, 8.5, false, [71, 85, 105]);
      if (result.provenance?.c2pa?.ai_disclosure_detected) {
        addText(
          `C2PA / XMP Credentials: ${result.provenance.c2pa.digital_source_type} (${(result.provenance.c2pa.detected_generators || []).join(', ')})`,
          9.5, true, [126, 34, 206]
        );
      } else {
        addText(`Provenance Note: ${result.provenance?.note || 'SHA-256 verified for this session.'}`, 8.5, false, [100, 116, 139]);
      }

      if (result.pdf_meta) {
        y += 4;
        addSectionTitle('2. PDF STRUCTURAL METADATA');
        addText(`Total Pages: ${result.pdf_meta.page_count}   |   Incremental Revisions (%%EOF): ${result.pdf_meta.incremental_updates}   |   Editor Trace: ${result.pdf_meta.editor_trace_detected ? 'YES (Suspicious)' : 'None Detected'}`, 9);
        addText(`Producer: ${result.pdf_meta.producer}   |   Creator: ${result.pdf_meta.creator}`, 9);
      }

      // ── Forensic Findings & AI Consensus ─────────────────────────────────
      y += 4;
      addSectionTitle(result.pdf_meta ? '3. FORENSIC FINDINGS & DETECTION RATIONALE' : '2. FORENSIC FINDINGS & DETECTION RATIONALE');
      (result.evidence || []).forEach((ev) => addText(`• ${ev}`, 9.2, false, [30, 41, 59], 6));

      if (result.ai_consensus?.reasoning) {
        y += 4;
        ensureSpace(56);
        doc.setFillColor(245, 243, 255);
        doc.setDrawColor(196, 181, 253);
        const reasonLines = doc.splitTextToSize(result.ai_consensus.reasoning, contentW - 24);
        const boxH = 26 + reasonLines.length * 12.5;
        doc.roundedRect(margin, y, contentW, boxH, 4, 4, 'FD');
        doc.setFont('helvetica', 'bold');
        doc.setFontSize(9);
        doc.setTextColor(109, 40, 217);
        doc.text(`MULTIMODAL AI REASONING (${result.ai_consensus.provider})`, margin + 10, y + 15);
        doc.setFont('helvetica', 'normal');
        doc.setFontSize(9);
        doc.setTextColor(30, 41, 59);
        doc.text(reasonLines, margin + 10, y + 29);
        y += boxH + 10;
      }

      // ── Page 2+: Visual Proof (Uploaded Media + Heatmaps / Spectrogram) ──
      const heatmaps = result.heatmaps || [];
      const hasVisuals = heatmaps.length > 0 || Boolean(result.spectrogram_url);

      if (hasVisuals) {
        doc.addPage();
        y = 44;
        addSectionTitle('VISUAL & SPECTRAL FORENSIC PROOF (UPLOADED MEDIA vs. DETECTION)');

        // Fetch and embed up to 2 Original vs Heatmap pairs
        for (let i = 0; i < Math.min(2, heatmaps.length); i++) {
          const hm = heatmaps[i];
          const origUrl = hm.original ? `${API_BASE}/api/media${hm.original.replace('/static', '')}` : null;
          const heatUrl = hm.heatmap ? `${API_BASE}/api/media${hm.heatmap.replace('/static', '')}` : null;
          const [origImg, heatImg] = await Promise.all([
            origUrl ? loadImageAsDataUrl(origUrl) : null,
            heatUrl && heatUrl !== origUrl ? loadImageAsDataUrl(heatUrl) : null,
          ]);

          if (origImg && heatImg) {
            const colW = (contentW - 14) / 2;
            const imgH = Math.min(185, Math.round((colW * origImg.h) / Math.max(1, origImg.w)));
            ensureSpace(imgH + 46);

            doc.setFont('helvetica', 'bold');
            doc.setFontSize(8.5);
            doc.setTextColor(71, 85, 105);
            doc.text(`UPLOADED MEDIA (${hm.timestamp_str || 'Sample'})`, margin, y + 10);
            doc.text(`DETECTION HEATMAP / SALIENCY (${(hm.fake_score * 100).toFixed(1)}% Risk)`, margin + colW + 14, y + 10);

            doc.addImage(origImg.dataUrl, 'JPEG', margin, y + 16, colW, imgH);
            doc.addImage(heatImg.dataUrl, 'JPEG', margin + colW + 14, y + 16, colW, imgH);
            y += imgH + 28;
          } else if (origImg || heatImg) {
            const single = origImg || heatImg;
            const maxW = contentW * 0.72;
            const imgH = Math.min(220, Math.round((maxW * single.h) / Math.max(1, single.w)));
            ensureSpace(imgH + 34);
            doc.setFont('helvetica', 'bold');
            doc.setFontSize(8.5);
            doc.setTextColor(71, 85, 105);
            doc.text(
              `${data.media_type === 'document' ? 'SCANNED PDF PAGE' : 'FORENSIC FRAME'} (${hm.timestamp_str || 'Sample'}) — Risk: ${(hm.fake_score * 100).toFixed(1)}%`,
              margin,
              y + 10
            );
            doc.addImage(single.dataUrl, 'JPEG', margin, y + 16, maxW, imgH);
            y += imgH + 28;
          }
        }

        if (result.spectrogram_url) {
          const specUrl = `${API_BASE}/api/media${result.spectrogram_url.replace('/static', '')}`;
          const specImg = await loadImageAsDataUrl(specUrl);
          if (specImg) {
            const imgH = Math.min(240, Math.round((contentW * specImg.h) / Math.max(1, specImg.w)));
            ensureSpace(imgH + 34);
            doc.setFont('helvetica', 'bold');
            doc.setFontSize(8.5);
            doc.setTextColor(71, 85, 105);
            doc.text('AUDIO MEL SPECTROGRAM & WAVEFORM ENERGY ENVELOPE', margin, y + 10);
            doc.addImage(specImg.dataUrl, 'JPEG', margin, y + 16, contentW, imgH);
            y += imgH + 24;
          }
        }
      }

      const totalPages = doc.getNumberOfPages();
      for (let p = 1; p <= totalPages; p++) {
        doc.setPage(p);
        drawFooter(p, totalPages);
      }

      const cleanName = (data.filename || 'analysis').replace(/[^\w.-]+/g, '_');
      doc.save(`SynthGuard_Report_${cleanName}.pdf`);
    } finally {
      setIsExporting(false);
    }
  };

  if (error) return <div className="text-red-500 text-center mt-20">{error}</div>;

  if (!data || data.status === 'processing') {
    return <ForensicLaserScanner mediaType={data?.media_type} />;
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
  const isFake = result.verdict === 'AI-GENERATED' || result.verdict === 'LIKELY_MANIPULATED' || result.verdict === 'AI-EDITED';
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
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link to="/history" className="inline-flex items-center gap-2 text-sm text-[#8b949e] hover:text-white">
          <ArrowLeft className="w-4 h-4" /> Back to History
        </Link>
        <div className="flex items-center gap-3">
          <span className="text-xs text-[#8b949e]">Mode: {result.analysis_mode || data.analysis_mode || 'standard'}</span>
          <button
            onClick={handleDownloadPdfReport}
            disabled={isExporting}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 disabled:opacity-60 text-white text-xs font-semibold shadow transition-colors"
          >
            <Download className="w-4 h-4" /> {isExporting ? 'Generating Report...' : 'Download Report (PDF)'}
          </button>
        </div>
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
          <p className="text-sm text-[#8b949e]">AI / Tamper Probability</p>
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
              {result.ai_consensus.real_parts && (
                <p className="text-xs text-green-400 mb-1"><span className="font-semibold">Real Regions:</span> {result.ai_consensus.real_parts}</p>
              )}
              {result.ai_consensus.ai_parts && (
                <p className="text-xs text-red-400 mb-1"><span className="font-semibold">AI / Edited Regions:</span> {result.ai_consensus.ai_parts}</p>
              )}
              <p className="text-xs text-[#8b949e]">
                AI / Forgery Probability: {(result.ai_consensus.ai_probability * 100).toFixed(1)}% ({result.ai_consensus.verdict})
              </p>
            </div>
          )}

          {result.pdf_meta && (
            <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-6">
              <h3 className="flex items-center gap-2 font-semibold text-white mb-4 border-b border-[#30363d] pb-2">
                <FileText className="w-4 h-4 text-emerald-400" /> PDF Structural Metadata
              </h3>
              <div className="space-y-2 text-sm text-[#8b949e]">
                <p><span className="text-white">Pages:</span> {result.pdf_meta.page_count}</p>
                <p><span className="text-white">Producer:</span> {result.pdf_meta.producer}</p>
                <p><span className="text-white">Creator:</span> {result.pdf_meta.creator}</p>
                <p><span className="text-white">Revisions (%%EOF):</span> {result.pdf_meta.incremental_updates}</p>
              </div>
            </div>
          )}

          <div className="bg-[#161b22] border border-[#30363d] rounded-xl p-6">
            <h3 className="flex items-center gap-2 font-semibold text-white mb-4 border-b border-[#30363d] pb-2">
              <FileBox className="w-4 h-4 text-blue-400" /> Provenance &amp; Media Info
            </h3>
            <div className="space-y-2 text-sm text-[#8b949e]">
              <p><span className="text-white">Filename:</span> {data.filename}</p>
              <p><span className="text-white">Size:</span> {result.provenance?.file_size_mb} MB</p>
              <p><span className="text-white">Format:</span> {result.provenance?.mime_type}</p>
              {result.media_info && result.media_info.width > 0 && (
                <p><span className="text-white">Resolution:</span> {result.media_info.width}×{result.media_info.height}</p>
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
            <h3 className="font-semibold text-white">
              {data.media_type === 'document' ? 'Scanned PDF Pages' : 'Forensic Visualization'}
            </h3>

            {result.heatmaps && result.heatmaps.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {result.heatmaps.map((hm, idx) => (
                  <div key={idx} className="space-y-2">
                    <img
                      src={`${API_BASE}/api/media${hm.heatmap.replace('/static', '')}`}
                      alt="Forensic View"
                      className="w-full rounded border border-purple-500/30"
                    />
                    <div className="flex justify-between text-xs text-[#8b949e]">
                      <span>{hm.timestamp_str}</span>
                      <span className={hm.fake_score >= 0.5 ? 'text-red-400' : 'text-green-400'}>
                        Risk: {(hm.fake_score * 100).toFixed(1)}%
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
          </div>
        </div>
      </div>
    </div>
  );
}
