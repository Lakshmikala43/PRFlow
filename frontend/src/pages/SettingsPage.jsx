import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, KeyRound, LogOut, Shield, Sliders } from 'lucide-react';
import { api } from '../services/api';

export default function SettingsPage({ githubStatus, onGitHubChanged }) {
  const [token, setToken] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const handleConnect = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      const res = await api.connectGitHub(token, 'pat');
      setToken('');
      setSuccess(`Connected GitHub account @${res.username}. Token encrypted and saved on server.`);
      onGitHubChanged(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDisconnect = async () => {
    setError('');
    setSuccess('');
    try {
      await api.disconnectGitHub();
      onGitHubChanged({ connected: false });
      setSuccess('Disconnected GitHub account.');
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <div style={{ marginBottom: 20 }}>
        <h2 style={{ margin: 0, fontSize: 22 }}>Settings & Authentication</h2>
        <p className="card-subtitle">
          Manage GitHub Personal Access Token authentication and security defaults.
        </p>
      </div>

      {error && (
        <div className="alert alert-error">
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}
      {success && (
        <div className="alert alert-success">
          <CheckCircle2 size={18} />
          <span>{success}</span>
        </div>
      )}

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <KeyRound size={17} color="var(--accent-purple)" />
                GitHub Authentication
              </h3>
              <p className="card-subtitle">
                Tokens are encrypted with Fernet at rest in SQLite and never exposed to the browser.
              </p>
            </div>
          </div>

          {githubStatus?.connected ? (
            <div
              style={{
                padding: 16,
                borderRadius: 10,
                background: 'var(--bg-base)',
                border: '1px solid var(--border-subtle)',
                marginBottom: 18,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  {githubStatus.avatar_url && (
                    <img
                      src={githubStatus.avatar_url}
                      alt={githubStatus.username}
                      style={{ width: 42, height: 42, borderRadius: '50%' }}
                    />
                  )}
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 15 }}>
                      {githubStatus.display_name}{' '}
                      <span style={{ color: 'var(--accent-emerald)', fontWeight: 500 }}>
                        @{githubStatus.username}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                      Token: <code className="mono">{githubStatus.token_preview}</code> · Scopes:{' '}
                      <code>{githubStatus.scopes || 'fine-grained / default'}</code>
                    </div>
                  </div>
                </div>
                <button className="btn btn-danger btn-sm" onClick={handleDisconnect}>
                  <LogOut size={14} /> Disconnect
                </button>
              </div>
            </div>
          ) : null}

          <form onSubmit={handleConnect}>
            <div className="form-group">
              <label className="form-label">
                {githubStatus?.connected ? 'Replace GitHub Personal Access Token' : 'GitHub Personal Access Token (PAT)'}
              </label>
              <input
                type="password"
                className="input"
                placeholder="ghp_xxxxxxxxxxxxxxxxxxxx or github_pat_..."
                value={token}
                onChange={(e) => setToken(e.target.value)}
                required
              />
            </div>
            <button className="btn btn-primary" type="submit" disabled={saving}>
              {saving ? 'Verifying with GitHub...' : 'Verify & Save Token'}
            </button>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <Sliders size={17} color="var(--accent-emerald)" />
                Automation & Safety Policy
              </h3>
              <p className="card-subtitle">Active runtime guardrails enforced by PRFlow backend</p>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {[
              ['Default Pull Request Target', '100 Pull Requests (editable 1–500)'],
              ['Batch Confirmation Gate', '10 PRs per batch — explicit user confirmation required per batch'],
              ['Branch Safety', 'Isolated PR branches only; never commits or force-pushes to default branch'],
              ['Duplicate Prevention', 'Checks live GitHub open/closed PRs & SQLite before proposing or pushing'],
              ['Pre-Commit Validation', 'Runs AST / syntax / pytest validation before committing any branch'],
            ].map(([title, desc]) => (
              <div
                key={title}
                style={{
                  padding: '10px 12px',
                  borderRadius: 8,
                  background: 'var(--bg-base)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <div style={{ fontWeight: 600, fontSize: 13, display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Shield size={13} color="var(--accent-emerald)" /> {title}
                </div>
                <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginTop: 2 }}>{desc}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
