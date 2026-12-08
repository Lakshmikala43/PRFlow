/**
 * PRFlow API Client — communicates exclusively with the Flask REST backend.
 * Never stores or exposes GitHub access tokens in frontend storage.
 */

const API_BASE = import.meta.env.VITE_API_BASE || '/api';

async function request(path, options = {}) {
  const config = {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  };

  const response = await fetch(`${API_BASE}${path}`, config);
  let payload = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }

  if (!response.ok) {
    const message = payload.error || payload.message || `Request failed with status ${response.status}`;
    const err = new Error(message);
    err.status = response.status;
    err.payload = payload;
    throw err;
  }

  return payload;
}

export const api = {
  health: () => request('/health'),

  // GitHub Auth
  getGitHubStatus: () => request('/github/status'),
  connectGitHub: (token, authType = 'pat') =>
    request('/github/connect', {
      method: 'POST',
      body: JSON.stringify({ token, auth_type: authType }),
    }),
  disconnectGitHub: () =>
    request('/github/disconnect', { method: 'POST' }),

  // Repositories
  validateRepository: (repositoryUrl) =>
    request('/repository/validate', {
      method: 'POST',
      body: JSON.stringify({ repository_url: repositoryUrl }),
    }),
  getRepositories: () => request('/repositories'),
  getRepositoryDetails: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return request(`/repository/details${qs ? `?${qs}` : ''}`);
  },

  // Analysis & Preview
  analyzeRepository: ({ repositoryUrl, prCount = 100, batchSize = 10, categories }) =>
    request('/repository/analyze', {
      method: 'POST',
      body: JSON.stringify({
        repository_url: repositoryUrl,
        pr_count: prCount,
        batch_size: batchSize,
        categories,
      }),
    }),
  previewImprovements: (jobId) =>
    request('/improvements/preview', {
      method: 'POST',
      body: JSON.stringify({ job_id: jobId }),
    }),

  // PR Generation & Batch Controls
  generatePullRequests: ({ jobId, approvedProposalIds, batchSize = 10, repositoryUrl, prCount = 100, categories }) =>
    request('/pull-requests/generate', {
      method: 'POST',
      body: JSON.stringify({
        job_id: jobId,
        approved_proposal_ids: approvedProposalIds,
        batch_size: batchSize,
        repository_url: repositoryUrl,
        pr_count: prCount,
        categories,
      }),
    }),
  approveBatch: (batchId) =>
    request(`/pull-requests/batches/${batchId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ async: true }),
    }),
  skipBatch: (batchId) =>
    request(`/pull-requests/batches/${batchId}/skip`, {
      method: 'POST',
    }),
  pauseJob: (jobId) =>
    request(`/pull-requests/jobs/${jobId}/pause`, { method: 'POST' }),
  resumeJob: (jobId) =>
    request(`/pull-requests/jobs/${jobId}/resume`, { method: 'POST' }),
  cancelJob: (jobId) =>
    request(`/pull-requests/jobs/${jobId}/cancel`, { method: 'POST' }),
  getJobStatus: (jobId) =>
    request(`/pull-requests/status${jobId ? `?job_id=${jobId}` : ''}`),

  // Pull Requests & Sync
  getPullRequests: (params = {}) => {
    const clean = Object.fromEntries(
      Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
    );
    const qs = new URLSearchParams(clean).toString();
    return request(`/pull-requests${qs ? `?${qs}` : ''}`);
  },
  syncPullRequests: (repositoryId = null) =>
    request('/pull-requests/sync', {
      method: 'POST',
      body: JSON.stringify(repositoryId ? { repository_id: repositoryId } : {}),
    }),

  // Analytics & Logs
  getDashboardAnalytics: (sync = false) =>
    request(`/dashboard/analytics${sync ? '?sync=1' : ''}`),
  getActivityLogs: (params = {}) => {
    const clean = Object.fromEntries(
      Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
    );
    const qs = new URLSearchParams(clean).toString();
    return request(`/activity-logs${qs ? `?${qs}` : ''}`);
  },
};
