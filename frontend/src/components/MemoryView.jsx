import React, { useEffect, useState } from 'react';
import { Brain, ShieldCheck, Trash2, Plus, RefreshCw } from 'lucide-react';
import { api } from '../api.js';

export default function MemoryView() {
  const [data, setData] = useState({ preferences: {}, frequent_apps: [], task_history: [] });
  const [prefKey, setPrefKey] = useState('');
  const [prefVal, setPrefVal] = useState('');

  const load = async () => {
    const res = await api.memory();
    setData(res);
  };

  useEffect(() => {
    load();
  }, []);

  const addPref = async () => {
    if (!prefKey.trim() || !prefVal.trim()) return;
    await api.setPreference(prefKey.trim(), prefVal.trim());
    setPrefKey('');
    setPrefVal('');
    load();
  };

  const removePref = async (key) => {
    await api.deletePreference(key);
    load();
  };

  return (
    <div className="view-scroll stack">
      <div className="row-between">
        <div>
          <h2 style={{ fontSize: 18 }}>Persistent Memory &amp; Security Audit Log</h2>
          <p className="muted">SQLite-backed user preferences, frequent application stats, and full execution trail.</p>
        </div>
        <button className="btn btn-sm" onClick={load}><RefreshCw size={14} /> Refresh</button>
      </div>

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <div className="card stack">
          <h3 className="row"><Brain size={16} /> User Preferences</h3>
          <div className="row">
            <input className="input" placeholder="Key (e.g. favorite_editor)" value={prefKey} onChange={(e) => setPrefKey(e.target.value)} />
            <input className="input" placeholder="Value (e.g. VS Code)" value={prefVal} onChange={(e) => setPrefVal(e.target.value)} />
            <button className="btn btn-primary btn-sm" onClick={addPref}><Plus size={14} /></button>
          </div>
          <table className="table">
            <thead><tr><th>Key</th><th>Value</th><th /></tr></thead>
            <tbody>
              {Object.entries(data.preferences || {}).map(([k, v]) => (
                <tr key={k}>
                  <td><span className="code-inline">{k}</span></td>
                  <td>{typeof v === 'string' ? v : JSON.stringify(v)}</td>
                  <td>
                    <button className="btn btn-danger btn-sm" onClick={() => removePref(k)}>
                      <Trash2 size={12} />
                    </button>
                  </td>
                </tr>
              ))}
              {Object.keys(data.preferences || {}).length === 0 && (
                <tr><td colSpan={3} className="muted">No preferences saved yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="card stack">
          <h3>Frequently Used Applications</h3>
          {data.frequent_apps?.length ? (
            <table className="table">
              <thead><tr><th>Application</th><th>Launches</th><th>Last Used</th></tr></thead>
              <tbody>
                {data.frequent_apps.map((a) => (
                  <tr key={a.app_key}>
                    <td>{a.display_name}</td>
                    <td><span className="pill accent">{a.launch_count}</span></td>
                    <td className="dim">{a.last_used_at?.slice(0, 16).replace('T', ' ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="muted">Launch an approved app to start tracking usage frequency.</div>
          )}
        </div>
      </div>

      <div className="card stack">
        <h3 className="row"><ShieldCheck size={16} /> Execution &amp; Permission Audit Log</h3>
        <table className="table">
          <thead>
            <tr><th>Time</th><th>Tool</th><th>Permission</th><th>Status</th><th>Summary</th></tr>
          </thead>
          <tbody>
            {(data.task_history || []).map((t) => (
              <tr key={t.id}>
                <td className="dim">{t.created_at?.slice(11, 19)}</td>
                <td><span className="code-inline">{t.tool_name}</span></td>
                <td><span className={`pill ${t.permission_level === 'confirm' ? 'warn' : t.permission_level === 'deny' ? 'danger' : 'accent'}`}>{t.permission_level}</span></td>
                <td><span className={`pill ${t.status === 'ok' || t.status === 'approved' ? 'success' : t.status === 'awaiting_confirmation' ? 'warn' : 'danger'}`}>{t.status}</span></td>
                <td className="muted">{t.result_summary}</td>
              </tr>
            ))}
            {(!data.task_history || data.task_history.length === 0) && (
              <tr><td colSpan={5} className="muted">No tool executions recorded yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
