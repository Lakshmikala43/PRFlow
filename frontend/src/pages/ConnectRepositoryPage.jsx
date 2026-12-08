import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  FolderGit2,
  GitBranch,
  GitPullRequest,
  KeyRound,
  Lock,
  Rocket,
  ShieldCheck,
  Star,
} from 'lucide-react';
import { api } from '../services/api';

export default function ConnectRepositoryPage({
  githubStatus,
  onGitHubChanged,
  onSelectRepoForGeneration,
  onNavigate,
}) {
  const [repoUrl, setRepoUrl] = useState('');
  const [tokenInput, setTokenInput] = useState('');
  const [connectingGh, setConnectingGh] = useState(false);
  const [validating, setValidating] = useState(false);
  const [activeRepo, setActiveRepo] = useState(null);
  const [repos, setRepos] = useState([]);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const loadRepos = async () => {
    try {
      const res = await api.getRepositories();
      setRepos(res.repositories || []);
    } catch {
      // ignore initial error
    }
  };

  useEffect(() => {
    loadRepos();
  }, []);

  const handleConnectGitHub = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    setConnectingGh(true);
    try {
      const res = await api.connectGitHub(tokenInput, 'pat');
      setTokenInput('');
      setSuccessMsg(`Authenticated with GitHub as @${res.username}.`);
      onGitHubChanged(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setConnectingGh(false);
    }
  };

  const handleValidateRepo = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    setValidating(true);
    try {
      const res = await api.validateRepository(repoUrl);
      setActiveRepo(res.repository);
      setSuccessMsg(`Connected to ${res.repository.full_name} via GitHub API.`);
      loadRepos();
    } catch (err) {
      setError(err.message);
    } finally {
      setValidating(false);
    }
  };

  return (
    <div>
      <div style={{ marginBottom: 20 }}>
        <h2 style={{ margin: 0, fontSize: 22 }}>Connect GitHub Repository</h2>
        <p className="card-subtitle">
          Validate a GitHub repository URL, verify write permissions, and inspect live metadata.
        </p>
      </div>

      {error && (
        <div className="alert alert-error">
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}
      {successMsg && (
        <div className="alert alert-success">
          <CheckCircle2 size={18} />
          <span>{successMsg}</span>
        </div>
      )}

      {!githubStatus?.connected && (
        <div className="card" style={{ marginBottom: 20, borderColor: 'rgba(249, 115, 22, 0.4)' }}>
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <KeyRound size={16} color="var(--accent-orange)" />
                Step 1: Authenticate GitHub Account
              </h3>
              <p className="card-subtitle">
                Enter a GitHub Personal Access Token with <code>repo</code> scope. Stored encrypted on the backend only.
              </p>
            </div>
          </div>
          <form onSubmit={handleConnectGitHub} style={{ display: 'flex', gap: 12 }}>
            <input
              type="password"
              className="input"
              placeholder="ghp_... or github_pat_..."
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              required
            />
            <button className="btn btn-orange" type="submit" disabled={connectingGh}>
              {connectingGh ? 'Verifying...' : 'Connect GitHub'}
            </button>
          </form>
        </div>
      )}

      <div className="card" style={{ marginBottom: 22 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <FolderGit2 size={17} color="var(--accent-purple)" />
              Repository URL
            </h3>
            <p className="card-subtitle">
              Example: <code>https://github.com/username/repository-name</code>
            </p>
          </div>
          {githubStatus?.connected && (
            <span className="badge badge-emerald">
              <ShieldCheck size={13} /> Authenticated as @{githubStatus.username}
            </span>
          )}
        </div>

        <form onSubmit={handleValidateRepo} style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
          <input
            type="url"
            className="input"
            style={{ flex: 1, minWidth: 280 }}
            placeholder="https://github.com/username/repository-name"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            required
          />
          <button className="btn btn-primary" type="submit" disabled={validating}>
            {validating ? 'Validating on GitHub...' : 'Validate & Connect'}
          </button>
        </form>

        {activeRepo && (
          <div
            style={{
              marginTop: 20,
              padding: 18,
              borderRadius: 12,
              background: 'var(--bg-base)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-start',
                flexWrap: 'wrap',
                gap: 12,
                marginBottom: 14,
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <h4 style={{ margin: 0, fontSize: 17 }}>{activeRepo.full_name}</h4>
                  {activeRepo.is_private ? (
                    <span className="badge badge-orange">
                      <Lock size={11} /> Private
                    </span>
                  ) : (
                    <span className="badge badge-muted">Public</span>
                  )}
                  {activeRepo.has_push_access ? (
                    <span className="badge badge-emerald">
                      <ShieldCheck size={12} /> Write Access Verified
                    </span>
                  ) : (
                    <span className="badge badge-red">
                      <AlertTriangle size={12} /> Read-Only (No Push Permission)
                    </span>
                  )}
                </div>
                <p style={{ margin: '6px 0 0', color: 'var(--text-secondary)', fontSize: 13 }}>
                  {activeRepo.description || 'No description provided on GitHub.'}
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <a
                  href={activeRepo.html_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-secondary btn-sm"
                >
                  <ExternalLink size={14} /> Open on GitHub
                </a>
                {activeRepo.has_push_access ? (
                  <button
                    className="btn btn-emerald btn-sm"
                    onClick={() => {
                      onSelectRepoForGeneration(activeRepo.html_url);
                      onNavigate('generate');
                    }}
                  >
                    <Rocket size={14} /> Generate PRs
                  </button>
                ) : null}
              </div>
            </div>

            <div className="stats-grid" style={{ marginBottom: 0 }}>
              <div className="stat-card" style={{ padding: 12 }}>
                <div className="stat-label">Default Branch</div>
                <div style={{ fontSize: 17, fontWeight: 700, marginTop: 4 }} className="mono">
                  <GitBranch size={14} style={{ marginRight: 6 }} />
                  {activeRepo.default_branch}
                </div>
              </div>
              <div className="stat-card" style={{ padding: 12 }}>
                <div className="stat-label">Existing Open PRs</div>
                <div style={{ fontSize: 17, fontWeight: 700, marginTop: 4 }}>
                  {activeRepo.existing_open_prs}
                </div>
              </div>
              <div className="stat-card" style={{ padding: 12 }}>
                <div className="stat-label">Existing Closed/Merged PRs</div>
                <div style={{ fontSize: 17, fontWeight: 700, marginTop: 4 }}>
                  {activeRepo.existing_closed_prs}
                </div>
              </div>
              <div className="stat-card" style={{ padding: 12 }}>
                <div className="stat-label">Language / Stars</div>
                <div style={{ fontSize: 17, fontWeight: 700, marginTop: 4 }}>
                  {activeRepo.language || 'Mixed'} · <Star size={13} /> {activeRepo.stars_count}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <GitPullRequest size={16} color="var(--accent-emerald)" />
            Connected Repositories ({repos.length})
          </h3>
        </div>
        {repos.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>No repositories connected yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Repository</th>
                  <th>Default Branch</th>
                  <th>Write Access</th>
                  <th>Existing PRs</th>
                  <th>PRFlow PRs</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {repos.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <a href={r.html_url} target="_blank" rel="noopener noreferrer" style={{ fontWeight: 600 }}>
                        {r.full_name}
                      </a>
                    </td>
                    <td className="mono">{r.default_branch}</td>
                    <td>
                      {r.has_push_access ? (
                        <span className="badge badge-emerald">Write Verified</span>
                      ) : (
                        <span className="badge badge-red">Read-Only</span>
                      )}
                    </td>
                    <td>
                      {r.existing_total_prs} ({r.existing_open_prs} open)
                    </td>
                    <td>{r.prflow_prs_count ?? 0}</td>
                    <td>
                      <button
                        className="btn btn-primary btn-sm"
                        onClick={() => {
                          onSelectRepoForGeneration(r.html_url);
                          onNavigate('generate');
                        }}
                      >
                        Select
                      </button>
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
