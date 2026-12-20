import { BrowserRouter as Router, Routes, Route, Link } from 'react-router-dom';
import { Activity, ShieldAlert, Upload, History as HistoryIcon, Home } from 'lucide-react';
import Dashboard from './pages/Dashboard';
import Analyze from './pages/Analyze';
import Results from './pages/Results';
import History from './pages/History';
import SynthChatbot from './components/SynthChatbot';

function App() {
  return (
    <Router>
      <div className="min-h-screen flex flex-col font-sans">
        {/* Navigation */}
        <nav className="border-b border-[#30363d] bg-[#161b22] px-6 py-4 flex items-center justify-between shadow-sm sticky top-0 z-50">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-gradient-to-br from-purple-600 to-red-500 rounded-lg">
              <ShieldAlert className="text-white w-6 h-6" />
            </div>
            <h1 className="text-xl font-bold tracking-tight text-white">Synth<span className="text-purple-400">Guard</span></h1>
          </div>
          
          <div className="flex items-center gap-6">
            <Link to="/" className="flex items-center gap-2 text-sm font-medium text-[#8b949e] hover:text-white transition-colors">
              <Home className="w-4 h-4" /> Dashboard
            </Link>
            <Link to="/analyze" className="flex items-center gap-2 text-sm font-medium text-[#8b949e] hover:text-white transition-colors">
              <Upload className="w-4 h-4" /> Analyze
            </Link>
            <Link to="/history" className="flex items-center gap-2 text-sm font-medium text-[#8b949e] hover:text-white transition-colors">
              <HistoryIcon className="w-4 h-4" /> History
            </Link>
          </div>
        </nav>

        {/* Main Content */}
        <main className="flex-1 p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/analyze" element={<Analyze />} />
            <Route path="/results/:id" element={<Results />} />
            <Route path="/history" element={<History />} />
          </Routes>
        </main>

        {/* Permanent Attribution Footer */}
        <footer className="border-t border-[#30363d] bg-[#0d1117] px-6 py-4 text-center text-xs text-[#8b949e]">
          SynthGuard • Lead Author: Ritik Gwala | Team: Kanishk Sharma, Devendra Baraniya, Chetan Rathore (Indore Hackathon)
        </footer>
        <SynthChatbot />
      </div>
    </Router>
  );
}

export default App;
