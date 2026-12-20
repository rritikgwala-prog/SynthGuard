import { useState, useRef, useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import axios from 'axios';
import { MessageSquare, X, Send, Sparkles, Loader2 } from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_URL || `http://${window.location.hostname}:3001`;

const QUICK_PROMPTS = [
  'Meri recent scan history dikhao',
  'Last scan ka result samjhao',
  'AI-EDITED aur AI-GENERATED me kya farq hai?',
];

export default function SynthChatbot() {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: 'Namaste! Main SynthGuard Assistant hoon. Aap apni scan history, kisi bhi result, ya AI detection ke baare me kuch bhi pooch sakte hain.',
    },
  ]);
  const endRef = useRef(null);
  const location = useLocation();

  const match = location.pathname.match(/^\/results\/([^/]+)/);
  const currentAnalysisId = match ? match[1] : null;

  useEffect(() => {
    if (open) endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, open]);

  const sendMessage = async (textToSend) => {
    const text = (textToSend ?? input).trim();
    if (!text || loading) return;

    const userMsg = { role: 'user', content: text };
    const nextHistory = [...messages, userMsg];
    setMessages(nextHistory);
    if (!textToSend) setInput('');
    setLoading(true);

    try {
      const res = await axios.post(
        `${API_BASE}/api/chat`,
        {
          message: text,
          history: nextHistory.slice(-8),
          currentAnalysisId,
        },
        { timeout: 25000 }
      );
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          content: res.data.reply,
          recent: /history|scan|recent/i.test(text) ? res.data.recent?.slice(0, 4) : null,
        },
      ]);
    } catch (err) {
      if (/history|scan|recent|last|verdict|stats/i.test(text)) {
        try {
          const [statsRes, histRes] = await Promise.all([
            axios.get(`${API_BASE}/api/stats`, { timeout: 10000 }),
            axios.get(`${API_BASE}/api/history?limit=5`, { timeout: 10000 }),
          ]);
          const st = statsRes.data || {};
          const items = histRes.data || [];
          const summary = items.length
            ? items.map(r => `• ${r.filename} → ${r.verdict || r.status}${r.confidence != null ? ` (${r.confidence}%)` : ''}`).join('\n')
            : 'Abhi koi scan history nahi hai.';
          setMessages(prev => [
            ...prev,
            {
              role: 'assistant',
              content: `Total Scans: ${st.total ?? 0} | Flagged: ${st.flagged ?? 0} | Real: ${st.real ?? 0}\n\nRecent Scans:\n${summary}`,
              recent: items.slice(0, 4),
            },
          ]);
          return;
        } catch {
          // fall through to generic error
        }
      }
      const msg =
        err?.response?.status === 404
          ? 'Chatbot backend abhi Render par deploy ho raha hai (2–3 min lagenge). Tab tak "Recent History" button use karein!'
          : 'Server se connect nahi ho paya. Thodi der baad dubara try karein.';
      setMessages(prev => [...prev, { role: 'assistant', content: msg }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-50">
      {!open && (
        <button
          onClick={() => setOpen(true)}
          className="flex items-center gap-2 px-4 py-3 rounded-full bg-purple-600 hover:bg-purple-500 text-white text-sm font-semibold shadow-[0_0_24px_rgba(124,58,237,0.45)] transition-transform hover:scale-105"
        >
          <MessageSquare className="w-4 h-4" /> Ask SynthGuard AI
        </button>
      )}

      {open && (
        <div className="w-[92vw] sm:w-96 h-[500px] max-h-[80vh] bg-[#0d1117] border border-[#30363d] rounded-2xl shadow-2xl flex flex-col overflow-hidden">
          {/* Header */}
          <div className="px-4 py-3 bg-[#161b22] border-b border-[#30363d] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-purple-400" />
              <span className="text-sm font-semibold text-white">SynthGuard Forensic Assistant</span>
            </div>
            <button onClick={() => setOpen(false)} className="text-[#8b949e] hover:text-white p-1">
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto chat-scroll p-3 space-y-3 text-sm">
            {messages.map((m, i) => (
              <div key={i} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                <div
                  className={`max-w-[85%] rounded-xl px-3.5 py-2.5 whitespace-pre-wrap leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-purple-600 text-white'
                      : 'bg-[#161b22] border border-[#30363d] text-[#c9d1d9]'
                  }`}
                >
                  {m.content}
                </div>
                {m.recent && m.recent.length > 0 && (
                  <div className="mt-2 w-[85%] space-y-1">
                    {m.recent.map(r => (
                      <Link
                        key={r.id}
                        to={`/results/${r.id}`}
                        onClick={() => setOpen(false)}
                        className="block px-2.5 py-1.5 rounded-lg bg-[#161b22] border border-[#30363d] hover:border-purple-500/60 text-xs text-[#8b949e] hover:text-white truncate"
                      >
                        {r.filename} — <span className="text-purple-300">{r.verdict || r.status}</span>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex items-center gap-2 text-xs text-[#8b949e] px-2">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-purple-400" /> Thinking...
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Quick Chips */}
          <div className="px-3 py-2 border-t border-[#30363d]/60 flex gap-1.5 overflow-x-auto no-scrollbar">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => sendMessage(q)}
                className="shrink-0 text-[11px] px-2.5 py-1 rounded-full border border-[#30363d] bg-[#161b22] text-[#8b949e] hover:text-white hover:border-purple-500/50"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => { e.preventDefault(); sendMessage(); }}
            className="p-2.5 bg-[#161b22] border-t border-[#30363d] flex items-center gap-2"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Poochho history ya scan ke baare me..."
              className="flex-1 bg-[#0d1117] border border-[#30363d] rounded-lg px-3 py-2 text-xs text-white placeholder-[#8b949e] focus:outline-none focus:border-purple-500"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="p-2 rounded-lg bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-white"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
