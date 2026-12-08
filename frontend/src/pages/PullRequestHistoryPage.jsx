import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ExternalLink, GitPullRequest, RefreshCw, Search } from 'lucide-react';
import { api } from '../services/api';
import StatusBadge from '../components/StatusBadge';

export default function PullRequestHistoryPage() {
  const [prs, setPrs] = useState([]);
  const [repos, setRepos] = useState([]);
  const [repoFilter, setRepoFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState('');

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [prRes, repoRes] = await Promise.all([
        api.getPullRequests({
          repository_id: repoFilter || undefined,
          status: statusFilter || undefined,
          per_page: 200,
        }),
        api.getRepositories(),
      ]);
      setPrs(prRes.pull_requests || []);
      setRepos(repoRes.repositories || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [repoFilter, statusFilter]);

  const handleSync = async () => {
    setSyncing(true);
    setError('');
    try {
      await api.syncPullRequests(repoFilter ? Number(repoFilter) : null);
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setSyncing(false);
    }
  };

  const filtered = useMemo(() => {
    if (!search.trim()) return prs;
    const q = search.toLowerCase();
    return prs.filter(
      (p) =>
        p.title.toLowerCase().includes(q) ||
        p.branch_name.toLowerCase().includes(q) ||
        p.repository_full_name.toLowerCase().includes(q) ||
        String(p.pr_number).includes(q)
    );
  }, [prs, search]);

  return (
    <div>
      <div className="card-header" style={{ marginBottom: 20 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 22 }}>Pull Request History</h2>
          <p className="card-subtitle">
            Every PR listed below links directly to its live Pull Request on GitHub.
          </p>
        </div>
        <button className="btn btn-primary" onClick={handleSync} disabled={syncing}>
          <RefreshCw size={15} className={syncing ? 'spin' : ''} />
          {syncing ? 'Syncing with GitHub...' : 'Sync GitHub Status'}
        </button>
      </div>

      {error && (
        <div className="alert alert-error">
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="card" style={{ marginBottom: 18 }}>
        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
          <div style={{ flex: 1, minWidth: 220, position: 'relative' }}>
            <Search
              size={15}
              style={{ position: 'absolute', left: 11, top: 12, color: 'var(--text-muted)' }}
            />
            <input
              className="input"
              style={{ paddingLeft: 34 }}
              placeholder="Search PR number, title, branch, or repo..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select
            className="select"
            style={{ width: 220 }}
            value={repoFilter}
            onChange={(e) => setRepoFilter(e.target.value)}
          >
            <option value="">All Repositories</option>
            {repos.map((r) => (
              <option key={r.id} value={r.id}>{r.full_name}</option>
            ))}
          </select>
          <select
            className="select"
            style={{ width: 160 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">All Statuses</option>
            <option value="open">Open</option>
            <option value="merged">Merged</option>
            <option value="closed">Closed</option>
          </select>
        </div>
      </div>

      <div className="card">
        {loading ? (
          <p style={{ color: 'var(--text-muted)' }}>Loading Pull Requests...</p>
        ) : filtered.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '36px 12px', color: 'var(--text-muted)' }}>
            <GitPullRequest size={32} style={{ marginBottom: 8, opacity: 0.6 }} />
            <div>No Pull Requests recorded yet.</div>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>PR Number</th>
                  <th>PR Title</th>
                  <th>Repository</th>
                  <th>Branch Name</th>
                  <th>Created Date</th>
                  <th>PR Status</th>
                  <th>GitHub URL</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((pr) => (
                  <tr key={pr.id}>
                    <td style={{ fontWeight: 700 }}>#{pr.pr_number}</td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{pr.title}</div>
                      {pr.category && (
                        <span className="badge badge-purple" style={{ marginTop: 4 }}>
                          {pr.category}
                        </span>
                      )}
                    </td>
                    <td className="mono" style={{ fontSize: 12.5 }}>{pr.repository_full_name}</td>
                    <td className="mono" style={{ fontSize: 12, color: '#c4b5fd' }}>{pr.branch_name}</td>
                    <td style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>
                      {pr.github_created_at || pr.created_at}
                    </td>
                    <td><StatusBadge status={pr.status} /></td>
                    <td>
                      <a
                        href={pr.html_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn btn-secondary btn-sm"
                      >
                        Open PR <ExternalLink size={12} />
                      </a>
                    </td>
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
