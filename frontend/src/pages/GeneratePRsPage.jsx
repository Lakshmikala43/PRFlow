import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  CheckSquare,
  ChevronDown,
  ChevronRight,
  Code2,
  ExternalLink,
  Eye,
  FileSearch,
  GitPullRequest,
  Pause,
  Play,
  Rocket,
  SkipForward,
  Square,
  XCircle,
} from 'lucide-react';
import { api } from '../services/api';
import DiffViewer from '../components/DiffViewer';
import StatusBadge from '../components/StatusBadge';

const ALL_CATEGORIES = [
  'Code Quality',
  'Documentation',
  'Unit Testing',
  'Bug Fixes',
  'Refactoring',
  'Security Improvements',
];

export default function GeneratePRsPage({ initialRepoUrl = '' }) {
  const [repoUrl, setRepoUrl] = useState(initialRepoUrl);
  const [prCount, setPrCount] = useState(100); // Default must always be 100
  const [batchSize, setBatchSize] = useState(10);
  const [categories, setCategories] = useState([...ALL_CATEGORIES]);
  const [connectedRepos, setConnectedRepos] = useState([]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [infoMsg, setInfoMsg] = useState('');

  // Analysis & Job state
  const [analysisData, setAnalysisData] = useState(null);
  const [jobState, setJobState] = useState(null);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [expandedDiffId, setExpandedDiffId] = useState(null);
  const [showPreview, setShowPreview] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState('ALL');

  const pollRef = useRef(null);

  useEffect(() => {
    if (initialRepoUrl) setRepoUrl(initialRepoUrl);
  }, [initialRepoUrl]);

  useEffect(() => {
    api
      .getRepositories()
      .then((res) => setConnectedRepos(res.repositories || []))
      .catch(() => {});
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  // Poll active running job
  useEffect(() => {
    const job = jobState?.job;
    if (job && job.status === 'running') {
      if (!pollRef.current) {
        pollRef.current = setInterval(async () => {
          try {
            const latest = await api.getJobStatus(job.id);
            setJobState(latest);
            if (latest.job.status !== 'running') {
              clearInterval(pollRef.current);
              pollRef.current = null;
            }
          } catch {
            // keep polling quietly
          }
        }, 1800);
      }
    } else if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, [jobState?.job?.id, jobState?.job?.status]);

  const toggleCategory = (cat) => {
    setCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  const handleAnalyze = async (previewMode = false) => {
    setError('');
    setInfoMsg('');
    const parsedCount = Number(prCount);
    if (!Number.isInteger(parsedCount) || parsedCount < 1 || parsedCount > 500) {
      setError('Number of Pull Requests must be an integer between 1 and 500.');
      return;
    }
    if (categories.length === 0) {
      setError('Select at least one improvement category.');
      return;
    }
    if (!repoUrl.trim()) {
      setError('Please enter a GitHub repository URL.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.analyzeRepository({
        repositoryUrl: repoUrl.trim(),
        prCount: parsedCount,
        batchSize: Number(batchSize) || 10,
        categories,
      });
      setAnalysisData(res);
      setJobState({
        job: { ...res.job, progress_percentage: 0 },
        batches: [],
        proposals: res.proposals || [],
        pull_requests: [],
      });
      setSelectedIds(new Set((res.proposals || []).map((p) => p.id)));
      setShowPreview(true);

      if (res.valid_proposals_count === 0) {
        setInfoMsg(
          `Scanned ${res.scanned_files} files in ${res.repository.full_name}. No new non-duplicate improvement opportunities matched the selected categories.`
        );
      } else if (res.valid_proposals_count < parsedCount) {
        setInfoMsg(
          `Scanned ${res.scanned_files} files. Found ${res.valid_proposals_count} genuine non-duplicate improvements out of ${parsedCount} requested. Only valid changes will be created.`
        );
      } else {
        setInfoMsg(
          `Analyzed ${res.scanned_files} files in ${res.repository.full_name} and prepared ${res.valid_proposals_count} genuine improvement proposals.`
        );
      }
      if (previewMode && res.proposals?.length > 0) {
        setExpandedDiffId(res.proposals[0].id);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handlePreviewChanges = async () => {
    if (jobState?.job?.id && jobState?.proposals?.length > 0) {
      setShowPreview(true);
      if (!expandedDiffId && jobState.proposals[0]) {
        setExpandedDiffId(jobState.proposals[0].id);
      }
      return;
    }
    await handleAnalyze(true);
  };

  const handlePrepareBatches = async () => {
    setError('');
    setInfoMsg('');
    const parsedCount = Number(prCount);
    if (!Number.isInteger(parsedCount) || parsedCount < 1 || parsedCount > 500) {
      setError('Number of Pull Requests must be an integer between 1 and 500.');
      return;
    }
    if (categories.length === 0) {
      setError('Select at least one improvement category.');
      return;
    }
    if (!repoUrl.trim()) {
      setError('Please enter a GitHub repository URL.');
      return;
    }

    setLoading(true);
    try {
      const activeJob = jobState?.job;
      const sameRepo =
        analysisData?.repository?.html_url?.toLowerCase() === repoUrl.trim().toLowerCase();
      const sameCount = Number(activeJob?.requested_pr_count) === parsedCount;
      const hasReadyProposals =
        activeJob?.status === 'ready_for_approval' &&
        (jobState?.proposals?.length || 0) > 0 &&
        sameRepo &&
        sameCount;

      let currentJobId = hasReadyProposals ? activeJob.id : null;
      let idsToApprove = hasReadyProposals ? Array.from(selectedIds) : [];

      if (!currentJobId) {
        const res = await api.analyzeRepository({
          repositoryUrl: repoUrl.trim(),
          prCount: parsedCount,
          batchSize: Number(batchSize) || 10,
          categories,
        });
        setAnalysisData(res);
        currentJobId = res.job.id;
        idsToApprove = (res.proposals || []).map((p) => p.id);
        setSelectedIds(new Set(idsToApprove));
        if (idsToApprove.length === 0) {
          setJobState({
            job: { ...res.job, progress_percentage: 0 },
            batches: [],
            proposals: [],
            pull_requests: [],
          });
          setInfoMsg(
            `Scanned ${res.scanned_files} files in ${res.repository.full_name}. All valid non-duplicate improvement opportunities have already been generated.`
          );
          setLoading(false);
          return;
        }
      }

      if (idsToApprove.length === 0) {
        setError('Please select at least one approved change from the proposal list.');
        setLoading(false);
        return;
      }

      const payload = await api.generatePullRequests({
        jobId: currentJobId,
        approvedProposalIds: idsToApprove,
        batchSize: Number(batchSize) || 10,
      });
      setJobState(payload);
      setInfoMsg(
        `Prepared ${payload.batches.length} batch(es). Please confirm Batch 1 below to create real Pull Requests on GitHub.`
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleApproveBatch = async (batchId) => {
    setError('');
    try {
      const payload = await api.approveBatch(batchId);
      setJobState(payload);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSkipBatch = async (batchId) => {
    setError('');
    try {
      const payload = await api.skipBatch(batchId);
      setJobState(payload);
    } catch (err) {
      setError(err.message);
    }
  };

  const handlePause = async () => {
    if (!jobState?.job?.id) return;
    try {
      setJobState(await api.pauseJob(jobState.job.id));
    } catch (err) {
      setError(err.message);
    }
  };

  const handleResume = async () => {
    if (!jobState?.job?.id) return;
    try {
      setJobState(await api.resumeJob(jobState.job.id));
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCancel = async () => {
    if (!jobState?.job?.id) return;
    try {
      setJobState(await api.cancelJob(jobState.job.id));
    } catch (err) {
      setError(err.message);
    }
  };

  const proposals = jobState?.proposals || [];
  const filteredProposals = useMemo(() => {
    if (categoryFilter === 'ALL') return proposals;
    return proposals.filter((p) => p.category === categoryFilter);
  }, [proposals, categoryFilter]);

  const batches = jobState?.batches || [];
  const job = jobState?.job;
  const createdPrs = jobState?.pull_requests || [];
  const awaitingBatch = batches.find((b) => b.status === 'awaiting_approval');

  return (
    <div>
      <div style={{ marginBottom: 20 }}>
        <h2 style={{ margin: 0, fontSize: 22 }}>Generate Pull Requests</h2>
        <p className="card-subtitle">
          Analyze real source code, inspect proposed diffs, confirm each batch, and push genuine Pull Requests to GitHub.
        </p>
      </div>

      {error && (
        <div className="alert alert-error">
          <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>{error}</span>
        </div>
      )}

      {infoMsg && (
        <div className="alert alert-info">
          <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>{infoMsg}</span>
        </div>
      )}

      {/* Configuration Card */}
      <div className="card" style={{ marginBottom: 22 }}>
        <div className="grid-2" style={{ gap: 18 }}>
          <div className="form-group">
            <label className="form-label">GitHub Repository URL</label>
            <input
              type="url"
              className="input"
              placeholder="https://github.com/username/repository-name"
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
            />
            {connectedRepos.length > 0 && (
              <div style={{ marginTop: 8, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {connectedRepos.slice(0, 5).map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setRepoUrl(r.html_url)}
                  >
                    {r.full_name}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
            <div className="form-group">
              <label className="form-label">Number of Pull Requests (Default: 100)</label>
              <input
                type="number"
                min={1}
                max={500}
                className="input"
                value={prCount}
                onChange={(e) => setPrCount(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Batch Size (Approval Gate)</label>
              <select
                className="select"
                value={batchSize}
                onChange={(e) => setBatchSize(Number(e.target.value))}
              >
                <option value={5}>5 PRs per batch</option>
                <option value={10}>10 PRs per batch (Default)</option>
                <option value={20}>20 PRs per batch</option>
                <option value={25}>25 PRs per batch</option>
              </select>
            </div>
          </div>
        </div>

        <div className="form-group">
          <label className="form-label">Improvement Categories</label>
          <div className="category-grid">
            {ALL_CATEGORIES.map((cat) => {
              const active = categories.includes(cat);
              return (
                <button
                  key={cat}
                  type="button"
                  className={`category-chip ${active ? 'selected' : ''}`}
                  onClick={() => toggleCategory(cat)}
                >
                  {active ? (
                    <CheckSquare size={16} color="var(--accent-purple)" />
                  ) : (
                    <Square size={16} />
                  )}
                  <span>{cat}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 8 }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => handleAnalyze(false)}
            disabled={loading}
          >
            <FileSearch size={16} />
            {loading ? 'Analyzing Repository...' : 'Analyze Repository'}
          </button>

          <button
            type="button"
            className="btn btn-secondary"
            onClick={handlePreviewChanges}
            disabled={loading}
          >
            <Eye size={16} />
            Preview Changes
          </button>

          <button
            type="button"
            className="btn btn-primary"
            onClick={handlePrepareBatches}
            disabled={
              loading ||
              ['running', 'awaiting_batch_approval', 'paused'].includes(job?.status)
            }
          >
            <Rocket size={16} />
            Generate Pull Requests
          </button>
        </div>
      </div>

      {/* Live Job Progress & Batch Confirmation */}
      {job && (
        <div className="card" style={{ marginBottom: 22 }}>
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <GitPullRequest size={17} color="var(--accent-emerald)" />
                Generation Job #{job.id} — {analysisData?.repository?.full_name || job.repository_full_name}
              </h3>
              <p className="card-subtitle">
                Batch execution requires explicit user confirmation before publishing each batch.
              </p>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <StatusBadge status={job.status} />
              {job.status === 'running' && (
                <button className="btn btn-orange btn-sm" onClick={handlePause}>
                  <Pause size={14} /> Pause
                </button>
              )}
              {job.status === 'paused' && (
                <button className="btn btn-emerald btn-sm" onClick={handleResume}>
                  <Play size={14} /> Resume
                </button>
              )}
              {['running', 'paused', 'awaiting_batch_approval'].includes(job.status) && (
                <button className="btn btn-danger btn-sm" onClick={handleCancel}>
                  <XCircle size={14} /> Cancel
                </button>
              )}
            </div>
          </div>

          <div className="stats-grid" style={{ marginBottom: 16 }}>
            <div className="stat-card" style={{ padding: 12 }}>
              <div className="stat-label">Requested PRs</div>
              <div className="stat-value" style={{ fontSize: 22 }}>{job.requested_pr_count}</div>
            </div>
            <div className="stat-card" style={{ padding: 12 }}>
              <div className="stat-label">Successfully Created</div>
              <div className="stat-value" style={{ fontSize: 22, color: 'var(--accent-emerald)' }}>
                {job.created_prs_count}
              </div>
            </div>
            <div className="stat-card" style={{ padding: 12 }}>
              <div className="stat-label">Failed</div>
              <div className="stat-value" style={{ fontSize: 22, color: 'var(--accent-red)' }}>
                {job.failed_prs_count}
              </div>
            </div>
            <div className="stat-card" style={{ padding: 12 }}>
              <div className="stat-label">Pending</div>
              <div className="stat-value" style={{ fontSize: 22, color: 'var(--accent-orange)' }}>
                {job.pending_prs_count}
              </div>
            </div>
            <div className="stat-card" style={{ padding: 12 }}>
              <div className="stat-label">Current Batch</div>
              <div className="stat-value" style={{ fontSize: 22 }}>
                {job.total_batches > 0 ? `${job.current_batch_number} / ${job.total_batches}` : '—'}
              </div>
            </div>
            <div className="stat-card" style={{ padding: 12 }}>
              <div className="stat-label">Progress</div>
              <div className="stat-value" style={{ fontSize: 22, color: 'var(--accent-purple)' }}>
                {job.progress_percentage ?? 0}%
              </div>
            </div>
          </div>

          <div className="progress-track" style={{ marginBottom: 18 }}>
            <div
              className="progress-fill"
              style={{ width: `${job.progress_percentage ?? 0}%` }}
            />
          </div>

          {job.error_message && (
            <div className="alert alert-warning">
              <AlertTriangle size={16} />
              <span>{job.error_message}</span>
            </div>
          )}

          {/* Explicit Batch Confirmation Prompt */}
          {awaitingBatch && job.status === 'awaiting_batch_approval' && (
            <div
              style={{
                padding: 16,
                borderRadius: 12,
                background: 'rgba(139, 92, 246, 0.1)',
                border: '1px solid rgba(139, 92, 246, 0.45)',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: 12,
                marginBottom: 16,
              }}
            >
              <div>
                <div style={{ fontWeight: 700, fontSize: 15 }}>
                  Confirm Batch {awaitingBatch.batch_number} ({awaitingBatch.planned_count} Pull Requests)
                </div>
                <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginTop: 2 }}>
                  Approving will create {awaitingBatch.planned_count} separate branches, validate & commit changes, push to GitHub, and open real Pull Requests.
                </div>
              </div>
              <div style={{ display: 'flex', gap: 10 }}>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleSkipBatch(awaitingBatch.id)}
                >
                  <SkipForward size={14} /> Skip Batch
                </button>
                <button
                  className="btn btn-emerald"
                  onClick={() => handleApproveBatch(awaitingBatch.id)}
                >
                  <Rocket size={15} /> Approve & Publish Batch {awaitingBatch.batch_number}
                </button>
              </div>
            </div>
          )}

          {/* Batch Queue */}
          {batches.length > 0 && (
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              {batches.map((b) => (
                <div
                  key={b.id}
                  style={{
                    padding: '10px 14px',
                    borderRadius: 10,
                    background: 'var(--bg-base)',
                    border: '1px solid var(--border-subtle)',
                    minWidth: 165,
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <strong style={{ fontSize: 13 }}>Batch {b.batch_number}</strong>
                    <StatusBadge status={b.status} />
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 6 }}>
                    {b.planned_count} planned · {b.success_count} created · {b.failed_count} failed
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Created PRs in Current Job */}
      {createdPrs.length > 0 && (
        <div className="card" style={{ marginBottom: 22 }}>
          <div className="card-header">
            <h3 className="card-title">
              <CheckCircle2 size={17} color="var(--accent-emerald)" />
              Created Pull Requests ({createdPrs.length})
            </h3>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>PR #</th>
                  <th>Title</th>
                  <th>Branch</th>
                  <th>Category</th>
                  <th>Status</th>
                  <th>GitHub URL</th>
                </tr>
              </thead>
              <tbody>
                {createdPrs.map((pr) => (
                  <tr key={pr.id}>
                    <td style={{ fontWeight: 700 }}>#{pr.pr_number}</td>
                    <td>{pr.title}</td>
                    <td className="mono" style={{ fontSize: 12 }}>{pr.branch_name}</td>
                    <td><span className="badge badge-purple">{pr.category}</span></td>
                    <td><StatusBadge status={pr.status} /></td>
                    <td>
                      <a
                        href={pr.html_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn btn-secondary btn-sm"
                      >
                        View PR <ExternalLink size={12} />
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Proposal Review & Diff Preview */}
      {showPreview && proposals.length > 0 && (
        <div className="card">
          <div className="card-header" style={{ flexWrap: 'wrap' }}>
            <div>
              <h3 className="card-title">
                <Code2 size={17} color="var(--accent-purple)" />
                Proposed Improvements ({selectedIds.size} of {proposals.length} approved)
              </h3>
              <p className="card-subtitle">
                Inspect unified diffs and select which changes to include before generating batches.
              </p>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <select
                className="select"
                style={{ width: 'auto' }}
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
              >
                <option value="ALL">All Categories</option>
                {ALL_CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
              {batches.length === 0 && (
                <>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => setSelectedIds(new Set(proposals.map((p) => p.id)))}
                  >
                    Select All
                  </button>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => setSelectedIds(new Set())}
                  >
                    Deselect All
                  </button>
                </>
              )}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {filteredProposals.map((prop) => {
              const checked = selectedIds.has(prop.id);
              const expanded = expandedDiffId === prop.id;
              return (
                <div
                  key={prop.id}
                  style={{
                    padding: 14,
                    borderRadius: 10,
                    background: 'var(--bg-base)',
                    border: `1px solid ${checked ? 'rgba(139, 92, 246, 0.35)' : 'var(--border-subtle)'}`,
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 12,
                      flexWrap: 'wrap',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      {batches.length === 0 && (
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => {
                            setSelectedIds((prev) => {
                              const next = new Set(prev);
                              if (next.has(prop.id)) next.delete(prop.id);
                              else next.add(prop.id);
                              return next;
                            });
                          }}
                        />
                      )}
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 13.5 }}>{prop.title}</div>
                        <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 2 }}>
                          <span className="mono">{prop.file_path}</span> · branch{' '}
                          <span className="mono" style={{ color: '#c4b5fd' }}>{prop.branch_name}</span>
                        </div>
                      </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span className="badge badge-purple">{prop.category}</span>
                      <StatusBadge status={prop.status} />
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setExpandedDiffId(expanded ? null : prop.id)}
                      >
                        {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        Diff
                      </button>
                    </div>
                  </div>

                  {prop.error_message && (
                    <div style={{ marginTop: 8, color: '#fca5a5', fontSize: 12 }}>
                      Error: {prop.error_message}
                    </div>
                  )}

                  {expanded && (
                    <div style={{ marginTop: 10 }}>
                      <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginBottom: 6 }}>
                        {prop.description}
                      </div>
                      <DiffViewer diff={prop.diff_preview} />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
