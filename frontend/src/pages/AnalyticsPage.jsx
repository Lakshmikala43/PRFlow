import React, { useEffect, useState } from 'react';
import { BarChart3, CheckCircle2, GitMerge, GitPullRequest, Layers, RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import StatusBadge from '../components/StatusBadge';

export default function AnalyticsPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);

  const loadAnalytics = async (sync = false) => {
    if (sync) setSyncing(true);
    else setLoading(true);
    try {
      const res = await api.getDashboardAnalytics(sync);
      setData(res);
    } finally {
      setLoading(false);
      setSyncing(false);
    }
  };

  useEffect(() => {
    loadAnalytics(false);
  }, []);

  const summary = data?.summary || {};
  const categories = summary.category_breakdown || [];
  const maxCat = Math.max(1, ...categories.map((c) => c.count));
  const repoActivity = summary.repository_activity || [];
  const history = data?.generation_history || [];

  return (
    <div>
      <div className="card-header" style={{ marginBottom: 20 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 22 }}>PRFlow Analytics</h2>
          <p className="card-subtitle">
            Distinguishes PRFlow-generated Pull Requests from pre-existing repository PRs.
          </p>
        </div>
        <button className="btn btn-secondary" onClick={() => loadAnalytics(true)} disabled={syncing}>
          <RefreshCw size={15} className={syncing ? 'spin' : ''} />
          {syncing ? 'Syncing...' : 'Refresh from GitHub'}
        </button>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">PRFlow PRs Created</span>
            <span className="stat-icon purple"><GitPullRequest size={16} /></span>
          </div>
          <div className="stat-value">{loading ? '—' : summary.prflow_total_prs ?? 0}</div>
          <div className="stat-meta">vs {summary.existing_total_prs ?? 0} pre-existing repo PRs</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Open / Closed / Merged</span>
            <span className="stat-icon emerald"><GitMerge size={16} /></span>
          </div>
          <div className="stat-value" style={{ fontSize: 22 }}>
            {summary.prflow_open_prs ?? 0} / {summary.prflow_closed_prs ?? 0} / {summary.prflow_merged_prs ?? 0}
          </div>
          <div className="stat-meta">PRFlow live GitHub status</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Successful Batches</span>
            <span className="stat-icon emerald"><CheckCircle2 size={16} /></span>
          </div>
          <div className="stat-value">{summary.successful_batches ?? 0}</div>
          <div className="stat-meta">Published with user confirmation</div>
        </div>
        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Failed Batches</span>
            <span className="stat-icon orange"><Layers size={16} /></span>
          </div>
          <div className="stat-value">{summary.failed_batches ?? 0}</div>
          <div className="stat-meta">{summary.failed_pr_attempts ?? 0} failed PR attempts total</div>
        </div>
      </div>

      <div className="grid-2" style={{ marginBottom: 22 }}>
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <BarChart3 size={16} color="var(--accent-purple)" />
              PRs by Improvement Category
            </h3>
          </div>
          {categories.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No PRs created through PRFlow yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {categories.map((cat) => (
                <div key={cat.category}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4, fontSize: 13 }}>
                    <span>{cat.category}</span>
                    <strong>{cat.count}</strong>
                  </div>
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{ width: `${Math.round((cat.count / maxCat) * 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Repository Activity Breakdown</h3>
          </div>
          {repoActivity.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No repositories connected yet.</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Repository</th>
                    <th>Existing Repo PRs</th>
                    <th>PRFlow PRs</th>
                    <th>Merged</th>
                  </tr>
                </thead>
                <tbody>
                  {repoActivity.map((r) => (
                    <tr key={r.id}>
                      <td className="mono" style={{ fontSize: 12.5 }}>{r.full_name}</td>
                      <td>{r.existing_total_prs} ({r.existing_open_prs} open)</td>
                      <td><strong>{r.prflow_total}</strong> ({r.prflow_open} open)</td>
                      <td>{r.prflow_merged}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Generation History</h3>
        </div>
        {history.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>No PR generation jobs run yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Job</th>
                  <th>Repository</th>
                  <th>Requested</th>
                  <th>Created</th>
                  <th>Failed</th>
                  <th>Status</th>
                  <th>Started</th>
                </tr>
              </thead>
              <tbody>
                {history.map((j) => (
                  <tr key={j.id}>
                    <td>#{j.id}</td>
                    <td className="mono" style={{ fontSize: 12.5 }}>{j.repository_full_name}</td>
                    <td>{j.requested_pr_count}</td>
                    <td style={{ color: 'var(--accent-emerald)', fontWeight: 600 }}>{j.created_prs_count}</td>
                    <td style={{ color: 'var(--accent-red)' }}>{j.failed_prs_count}</td>
                    <td><StatusBadge status={j.status} /></td>
                    <td style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{j.created_at}</td>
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
