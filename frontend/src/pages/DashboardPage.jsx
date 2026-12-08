import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ExternalLink,
  FolderGit2,
  GitMerge,
  GitPullRequest,
  GitPullRequestClosed,
  RefreshCw,
  Rocket,
  XOctagon,
} from 'lucide-react';
import { api } from '../services/api';
import StatusBadge from '../components/StatusBadge';

export default function DashboardPage({ onNavigate, githubStatus }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState('');

  const loadDashboard = async (sync = false) => {
    try {
      setError('');
      if (sync) setSyncing(true);
      else setLoading(true);
      const res = await api.getDashboardAnalytics(sync);
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setSyncing(false);
    }
  };

  useEffect(() => {
    loadDashboard(false);
  }, []);

  const summary = data?.summary || {};
  const recentPrs = data?.recent_pull_requests || [];
  const recentLogs = data?.recent_activity || [];

  const stats = [
    {
      label: 'Connected Repositories',
      value: summary.connected_repositories ?? 0,
      meta: 'Verified GitHub repositories',
      icon: FolderGit2,
      tone: 'purple',
    },
    {
      label: 'Total PRs Created',
      value: summary.prflow_total_prs ?? 0,
      meta: `${summary.existing_total_prs ?? 0} pre-existing on GitHub`,
      icon: GitPullRequest,
      tone: 'emerald',
    },
    {
      label: 'Open PRs',
      value: summary.prflow_open_prs ?? 0,
      meta: `${summary.existing_open_prs ?? 0} existing open in repos`,
      icon: GitPullRequest,
      tone: 'emerald',
    },
    {
      label: 'Closed PRs',
      value: summary.prflow_closed_prs ?? 0,
      meta: 'Closed without merge',
      icon: GitPullRequestClosed,
      tone: 'orange',
    },
    {
      label: 'Merged PRs',
      value: summary.prflow_merged_prs ?? 0,
      meta: 'Accepted on GitHub',
      icon: GitMerge,
      tone: 'purple',
    },
    {
      label: 'Failed PR Attempts',
      value: summary.failed_pr_attempts ?? 0,
      meta: 'Validation or push rejections',
      icon: XOctagon,
      tone: 'red',
    },
  ];

  return (
    <div>
      <div className="card-header" style={{ marginBottom: 20 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 22 }}>Operations Overview</h2>
          <p className="card-subtitle">
            Live metrics synchronized with GitHub REST API and local SQLite state.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button
            className="btn btn-secondary"
            onClick={() => loadDashboard(true)}
            disabled={syncing}
          >
            <RefreshCw size={15} className={syncing ? 'spin' : ''} />
            {syncing ? 'Syncing GitHub...' : 'Sync Live Data'}
          </button>
          <button
            className="btn btn-primary"
            onClick={() => onNavigate('generate')}
          >
            <Rocket size={15} />
            Generate Pull Requests
          </button>
        </div>
      </div>

      {!githubStatus?.connected && (
        <div className="alert alert-warning">
          <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} />
          <div>
            <strong>GitHub not connected.</strong> Connect your GitHub Personal Access Token in{' '}
            <button
              className="btn btn-sm btn-orange"
              style={{ marginLeft: 8 }}
              onClick={() => onNavigate('settings')}
            >
              Connect GitHub
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="alert alert-error">
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="stats-grid">
        {stats.map((s) => {
          const Icon = s.icon;
          return (
            <div className="stat-card" key={s.label}>
              <div className="stat-top">
                <span className="stat-label">{s.label}</span>
                <span className={`stat-icon ${s.tone}`}>
                  <Icon size={17} />
                </span>
              </div>
              <div className="stat-value">{loading ? '—' : s.value}</div>
              <div className="stat-meta">{s.meta}</div>
            </div>
          );
        })}
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <GitPullRequest size={16} color="var(--accent-emerald)" />
                Recent Pull Requests
              </h3>
              <p className="card-subtitle">Created directly on GitHub via PRFlow</p>
            </div>
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('history')}
            >
              View All
            </button>
          </div>

          {recentPrs.length === 0 ? (
            <p style={{ color: 'var(--text-muted)', margin: '18px 0' }}>
              No Pull Requests generated yet. Connect a repository and run an analysis to begin.
            </p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>PR</th>
                    <th>Repository</th>
                    <th>Status</th>
                    <th>Link</th>
                  </tr>
                </thead>
                <tbody>
                  {recentPrs.map((pr) => (
                    <tr key={pr.id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>#{pr.pr_number}</div>
                        <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                          {pr.title}
                        </div>
                      </td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {pr.repository_full_name}
                      </td>
                      <td>
                        <StatusBadge status={pr.status} />
                      </td>
                      <td>
                        <a
                          href={pr.html_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="btn btn-secondary btn-sm"
                        >
                          <ExternalLink size={13} />
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <Activity size={16} color="var(--accent-purple)" />
                Recent Activity
              </h3>
              <p className="card-subtitle">Real-time automation & GitHub events</p>
            </div>
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('logs')}
            >
              Full Logs
            </button>
          </div>

          {recentLogs.length === 0 ? (
            <p style={{ color: 'var(--text-muted)', margin: '18px 0' }}>
              No activity recorded yet.
            </p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {recentLogs.map((log) => (
                <div
                  key={log.id}
                  style={{
                    padding: '10px 12px',
                    borderRadius: 8,
                    background: 'var(--bg-base)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      marginBottom: 4,
                    }}
                  >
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
                      {log.event_type}
                    </span>
                    <span style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
                      {log.created_at}
                    </span>
                  </div>
                  <div style={{ fontSize: 13 }}>{log.message}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
