import React from 'react';
import { CheckCircle2, Clock, GitMerge, GitPullRequest, PauseCircle, XCircle } from 'lucide-react';

const STATUS_MAP = {
  open: { label: 'Open', cls: 'badge-emerald', Icon: GitPullRequest },
  merged: { label: 'Merged', cls: 'badge-purple', Icon: GitMerge },
  closed: { label: 'Closed', cls: 'badge-orange', Icon: XCircle },
  completed: { label: 'Completed', cls: 'badge-emerald', Icon: CheckCircle2 },
  completed_partial: { label: 'Completed (Partial)', cls: 'badge-orange', Icon: CheckCircle2 },
  pr_created: { label: 'PR Created', cls: 'badge-emerald', Icon: GitPullRequest },
  running: { label: 'Running', cls: 'badge-purple', Icon: Clock },
  processing: { label: 'Processing', cls: 'badge-purple', Icon: Clock },
  awaiting_approval: { label: 'Awaiting Approval', cls: 'badge-orange', Icon: Clock },
  awaiting_batch_approval: { label: 'Awaiting Batch Approval', cls: 'badge-orange', Icon: Clock },
  ready_for_approval: { label: 'Ready for Review', cls: 'badge-purple', Icon: Clock },
  paused: { label: 'Paused', cls: 'badge-orange', Icon: PauseCircle },
  failed: { label: 'Failed', cls: 'badge-red', Icon: XCircle },
  cancelled: { label: 'Cancelled', cls: 'badge-muted', Icon: XCircle },
  skipped: { label: 'Skipped', cls: 'badge-muted', Icon: XCircle },
  proposed: { label: 'Proposed', cls: 'badge-purple', Icon: Clock },
  queued: { label: 'Queued', cls: 'badge-muted', Icon: Clock },
  partial: { label: 'Partial', cls: 'badge-orange', Icon: CheckCircle2 },
};

export default function StatusBadge({ status }) {
  const key = (status || '').toLowerCase();
  const cfg = STATUS_MAP[key] || { label: status || 'Unknown', cls: 'badge-muted', Icon: Clock };
  const Icon = cfg.Icon;
  return (
    <span className={`badge ${cfg.cls}`}>
      <Icon size={12} />
      {cfg.label}
    </span>
  );
}
