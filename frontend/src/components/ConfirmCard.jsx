import React, { useState } from 'react';
import { ShieldAlert, Check, X } from 'lucide-react';

export default function ConfirmCard({ confirmation, onDecide }) {
  const [busy, setBusy] = useState(false);

  const handle = async (approved) => {
    setBusy(true);
    try {
      await onDecide(confirmation.id, approved);
    } finally {
      setBusy(false);
    }
  };

  const isResolved = confirmation.status && confirmation.status !== 'pending';

  return (
    <div className="confirm-card">
      <div className="row-between">
        <div className="row" style={{ color: 'var(--warn)', fontWeight: 600 }}>
          <ShieldAlert size={16} />
          <span>Confirmation Required ({confirmation.risk_level || 'medium'})</span>
        </div>
        <span className={`pill ${isResolved ? 'accent' : 'warn'}`}>
          {confirmation.status || 'pending'}
        </span>
      </div>
      <div>{confirmation.summary}</div>
      <div className="dim">
        Tool: <span className="code-inline">{confirmation.tool_name}</span>
      </div>
      {!isResolved && (
        <div className="row" style={{ marginTop: 4 }}>
          <button className="btn btn-success btn-sm" disabled={busy} onClick={() => handle(true)}>
            <Check size={14} /> Approve
          </button>
          <button className="btn btn-danger btn-sm" disabled={busy} onClick={() => handle(false)}>
            <X size={14} /> Reject
          </button>
        </div>
      )}
    </div>
  );
}
