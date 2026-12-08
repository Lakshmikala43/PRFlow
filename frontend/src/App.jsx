import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  FolderGit2,
  GitPullRequest,
  History,
  LayoutDashboard,
  ScrollText,
  Settings,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { api } from './services/api';
import DashboardPage from './pages/DashboardPage';
import ConnectRepositoryPage from './pages/ConnectRepositoryPage';
import GeneratePRsPage from './pages/GeneratePRsPage';
import PullRequestHistoryPage from './pages/PullRequestHistoryPage';
import AnalyticsPage from './pages/AnalyticsPage';
import ActivityLogsPage from './pages/ActivityLogsPage';
import SettingsPage from './pages/SettingsPage';

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'connect', label: 'Connect Repository', icon: FolderGit2 },
  { id: 'generate', label: 'Generate Pull Requests', icon: Sparkles },
  { id: 'history', label: 'Pull Request History', icon: History },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'logs', label: 'Activity Logs', icon: ScrollText },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function App() {
  const [activePage, setActivePage] = useState('dashboard');
  const [githubStatus, setGithubStatus] = useState({ connected: false });
  const [backendOnline, setBackendOnline] = useState(true);
  const [selectedRepoUrl, setSelectedRepoUrl] = useState('');

  useEffect(() => {
    api
      .health()
      .then(() => setBackendOnline(true))
      .catch(() => setBackendOnline(false));

    api
      .getGitHubStatus()
      .then((res) => setGithubStatus(res))
      .catch(() => {});
  }, []);

  const currentNav = NAV_ITEMS.find((n) => n.id === activePage) || NAV_ITEMS[0];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <GitPullRequest size={20} />
          </div>
          <div>
            <div className="brand-name">PRFlow</div>
            <div className="brand-tag">Real GitHub PR Engine</div>
          </div>
        </div>

        <nav className="nav-list">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                className={`nav-item ${activePage === item.id ? 'active' : ''}`}
                onClick={() => setActivePage(item.id)}
              >
                <Icon size={17} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
            <Activity
              size={13}
              color={backendOnline ? 'var(--accent-emerald)' : 'var(--accent-red)'}
            />
            <span>API: {backendOnline ? 'Connected' : 'Offline'}</span>
          </div>
          <div>Default PR Target: 100</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-title">
            <span>{currentNav.label}</span>
          </div>
          <div className="topbar-actions">
            {githubStatus?.connected ? (
              <button
                className="badge badge-emerald"
                style={{ cursor: 'pointer', padding: '6px 12px' }}
                onClick={() => setActivePage('settings')}
              >
                <ShieldCheck size={14} />@{githubStatus.username}
              </button>
            ) : (
              <button
                className="btn btn-orange btn-sm"
                onClick={() => setActivePage('settings')}
              >
                Connect GitHub
              </button>
            )}
          </div>
        </header>

        <main className="page-content">
          {activePage === 'dashboard' && (
            <DashboardPage onNavigate={setActivePage} githubStatus={githubStatus} />
          )}
          {activePage === 'connect' && (
            <ConnectRepositoryPage
              githubStatus={githubStatus}
              onGitHubChanged={setGithubStatus}
              onSelectRepoForGeneration={setSelectedRepoUrl}
              onNavigate={setActivePage}
            />
          )}
          {activePage === 'generate' && (
            <GeneratePRsPage initialRepoUrl={selectedRepoUrl} />
          )}
          {activePage === 'history' && <PullRequestHistoryPage />}
          {activePage === 'analytics' && <AnalyticsPage />}
          {activePage === 'logs' && <ActivityLogsPage />}
          {activePage === 'settings' && (
            <SettingsPage
              githubStatus={githubStatus}
              onGitHubChanged={setGithubStatus}
            />
          )}
        </main>
      </div>
    </div>
  );
}
