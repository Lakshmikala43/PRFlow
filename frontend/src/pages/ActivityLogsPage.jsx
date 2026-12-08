import React, { useEffect, useState } from 'react';
import { RefreshCw, ScrollText } from 'lucide-react';
import { api } from '../services/api';

export default function ActivityLogsPage() {
  const [logs, setLogs] = useState([]);
  const [level, setLevel] = useState('');
  const [loading, setLoading] = useState(true);

  const loadLogs = async () => {
    setLoading(true);
    try {
      const res = await api.getActivityLogs({ level: level || undefined, limit: 200 });
      setLogs(res.logs || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadLogs();
  }, [level]);

  return (
    <div>
      <div className="card-header" style={{ marginBottom: 20 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 22 }}>Activity Logs</h2>
          <p className="card-subtitle">
            Audit trail of GitHub connections, repository analyses, batch approvals, and PR outcomes.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <select
            className="select"
            style={{ width: 150 }}
            value={level}
            onChange={(e) => setLevel(e.target.value)}
          >
            <option value="">All Levels</option>
            <option value="info">Info</option>
            <option value="success">Success</option>
            <option value="warning">Warning</option>
            <option value="error">Error</option>
          </select>
          <button className="btn btn-secondary" onClick={loadLogs}>
            <RefreshCw size={15} /> Refresh
          </button>
        </div>
      </div>

      <div className="card">
        {loading ? (
          <p style={{ color: 'var(--text-muted)' }}>Loading logs...</p>
        ) : logs.length === 0 ? (
          <div style={{ textAlign: 'center', padding: 32, color: 'var(--text-muted)' }}>
            <ScrollText size={28} style={{ marginBottom: 8, opacity: 0.6 }} />
            <div>No activity logs found.</div>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Time (UTC)</th>
                  <th>Level</th>
                  <th>Event</th>
                  <th>Repository</th>
                  <th>Message</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td className="mono" style={{ fontSize: 12, whiteSpace: 'nowrap' }}>
                      {log.created_at}
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          log.level === 'success'
                            ? 'badge-emerald'
                            : log.level === 'error'
                            ? 'badge-red'
                            : log.level === 'warning'
                            ? 'badge-orange'
                            : 'badge-purple'
                        }`}
                      >
                        {log.level}
                      </span>
                    </td>
                    <td className="mono" style={{ fontSize: 12 }}>{log.event_type}</td>
                    <td className="mono" style={{ fontSize: 12 }}>{log.repository_full_name || '—'}</td>
                    <td>{log.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
