import React from 'react';

export default function DiffViewer({ diff }) {
  if (!diff) return null;
  const lines = diff.split('\n');

  return (
    <pre className="diff-box">
      {lines.map((line, idx) => {
        let cls = '';
        if (line.startsWith('+') && !line.startsWith('+++')) {
          cls = 'diff-line-add';
        } else if (line.startsWith('-') && !line.startsWith('---')) {
          cls = 'diff-line-del';
        } else if (line.startsWith('@@') || line.startsWith('---') || line.startsWith('+++')) {
          cls = 'diff-line-hunk';
        }
        return (
          <span key={idx} className={cls}>
            {line || ' '}
          </span>
        );
      })}
    </pre>
  );
}
