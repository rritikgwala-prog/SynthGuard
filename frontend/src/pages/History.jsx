import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { formatDistanceToNow } from 'date-fns';
import { ShieldAlert, ShieldCheck, ShieldQuestion, FileVideo, FileAudio, Image as ImageIcon, FileText, ExternalLink, Trash2 } from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_URL || `http://${window.location.hostname}:3001`;

function cleanFilename(name = '') {
  return name.replace(/^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_)+/i, '');
}

export default function History() {
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('all');

  const fetchHistory = () => {
    axios.get(`${API_BASE}/api/history`)
      .then(res => {
        setHistory(res.data);
        setLoading(false);
      })
      .catch(err => {
        console.error(err);
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchHistory();
  }, []);

  const handleDelete = async (id) => {
    try {
      await axios.delete(`${API_BASE}/api/analysis/${id}`);
      setHistory(prev => prev.filter(item => item.id !== id));
    } catch (err) {
      console.error('Delete failed', err);
    }
  };

  if (loading) return <div className="text-center mt-20 text-[#8b949e]">Loading history...</div>;

  const filtered = history.filter(item => {
    if (filter === 'flagged') return item.verdict === 'AI-GENERATED' || item.verdict === 'LIKELY_MANIPULATED' || item.verdict === 'AI-EDITED';
    if (filter === 'real') return item.verdict === 'LIKELY_REAL';
    return true;
  });

  return (
    <div className="max-w-4xl mx-auto mt-6">
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <h2 className="text-2xl font-bold text-white">Recent Analyses</h2>
        <div className="flex gap-2">
          {['all', 'flagged', 'real'].map(tab => (
            <button
              key={tab}
              onClick={() => setFilter(tab)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize border transition-colors ${
                filter === tab
                  ? 'border-purple-500 bg-purple-500/20 text-white'
                  : 'border-[#30363d] text-[#8b949e] hover:text-white'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="text-center p-12 bg-[#161b22] border border-[#30363d] rounded-xl text-[#8b949e]">
          No analysis history found. <Link to="/analyze" className="text-purple-400 hover:underline">Analyze a file</Link>.
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map(item => {
            const isFake = item.verdict?.includes('FAKE') || item.verdict?.includes('AI') || item.verdict?.includes('MANIPULATED');
            const isUncertain = item.verdict === 'UNCERTAIN';
            return (
              <div key={item.id} className="bg-[#161b22] border border-[#30363d] rounded-xl p-4 flex items-center justify-between hover:border-[#8b949e] transition-colors">
                <div className="flex items-center gap-4 min-w-0">
                  {item.media_type === 'video' ? (
                    <FileVideo className="w-8 h-8 text-blue-400 shrink-0" />
                  ) : item.media_type === 'image' ? (
                    <ImageIcon className="w-8 h-8 text-purple-400 shrink-0" />
                  ) : item.media_type === 'document' ? (
                    <FileText className="w-8 h-8 text-emerald-400 shrink-0" />
                  ) : (
                    <FileAudio className="w-8 h-8 text-orange-400 shrink-0" />
                  )}
                  <div className="min-w-0">
                    <h3 className="text-white font-medium truncate max-w-md">{cleanFilename(item.filename)}</h3>
                    <p className="text-xs text-[#8b949e]">{formatDistanceToNow(new Date(item.created_at))} ago • {item.status}</p>
                  </div>
                </div>

                <div className="flex items-center gap-4 shrink-0">
                  {item.status === 'completed' && (
                    <div className="flex items-center gap-2">
                      {isFake ? (
                        <ShieldAlert className="w-5 h-5 text-red-500" />
                      ) : isUncertain ? (
                        <ShieldQuestion className="w-5 h-5 text-yellow-400" />
                      ) : (
                        <ShieldCheck className="w-5 h-5 text-green-500" />
                      )}
                      <span className={`text-sm font-bold ${isFake ? 'text-red-500' : isUncertain ? 'text-yellow-400' : 'text-green-500'}`}>
                        {item.verdict?.replace('_', ' ')}
                      </span>
                    </div>
                  )}
                  <Link to={`/results/${item.id}`} className="p-2 hover:bg-[#30363d] rounded-lg transition-colors" title="View Results">
                    <ExternalLink className="w-5 h-5 text-[#8b949e]" />
                  </Link>
                  <button
                    onClick={() => handleDelete(item.id)}
                    className="p-2 hover:bg-red-500/20 rounded-lg transition-colors text-[#8b949e] hover:text-red-400"
                    title="Delete Entry"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
