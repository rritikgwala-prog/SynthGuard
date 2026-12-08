import fs from 'fs';
import path from 'path';

const dbPath = process.env.JSON_DB_PATH || path.join(process.cwd(), 'synthguard_db.json');

// Initialize JSON DB
let analyses = [];
if (fs.existsSync(dbPath)) {
  try {
    analyses = JSON.parse(fs.readFileSync(dbPath, 'utf8'));
    let recovered = false;
    for (const item of analyses) {
      if (item.status === 'processing') {
        item.status = 'failed';
        item.error_msg = 'Analysis was interrupted by a server restart. Please upload again.';
        recovered = true;
      }
    }
    if (recovered) {
      fs.writeFileSync(dbPath, JSON.stringify(analyses, null, 2));
    }
  } catch (e) {
    console.error("Failed to load JSON DB", e);
  }
} else {
  fs.writeFileSync(dbPath, JSON.stringify(analyses));
}

function saveDb() {
  fs.writeFileSync(dbPath, JSON.stringify(analyses, null, 2));
}

export const dbService = {
  createAnalysis(data) {
    analyses.unshift({
      id: data.id,
      filename: data.filename,
      media_type: data.media_type,
      analysis_mode: data.analysis_mode,
      status: data.status,
      created_at: new Date().toISOString()
    });
    saveDb();
  },

  updateAnalysis(id, resultData) {
    const record = analyses.find(a => a.id === id);
    if (record) {
      record.status = 'completed';
      record.verdict = resultData.verdict;
      record.confidence = resultData.confidence;
      record.risk_level = resultData.risk_level;
      record.fake_score = resultData.fake_score || resultData.avg_fake_score || 0;
      record.model_name = resultData.model_name || 'unknown';
      record.result_data = resultData;
      saveDb();
    }
  },

  failAnalysis(id, errorMsg) {
    const record = analyses.find(a => a.id === id);
    if (record) {
      record.status = 'failed';
      record.error_msg = errorMsg;
      saveDb();
    }
  },

  getAnalysis(id) {
    return analyses.find(a => a.id === id);
  },

  deleteAnalysis(id) {
    const idx = analyses.findIndex(a => a.id === id);
    if (idx === -1) return false;
    analyses.splice(idx, 1);
    saveDb();
    return true;
  },

  getStats() {
    const completed = analyses.filter(a => a.status === 'completed');
    const flagged = completed.filter(a => a.verdict === 'AI-GENERATED' || a.verdict === 'LIKELY_MANIPULATED');
    return {
      total: analyses.length,
      completed: completed.length,
      flagged: flagged.length,
      real: completed.filter(a => a.verdict === 'LIKELY_REAL').length
    };
  },

  getHistory(limit = 30) {
    return analyses.slice(0, limit);
  }
};
