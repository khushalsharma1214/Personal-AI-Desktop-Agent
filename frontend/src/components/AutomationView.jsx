import React, { useEffect, useState } from 'react';
import { AppWindow, Play, Clock, Trash2, Plus, RefreshCw, Search } from 'lucide-react';
import { api } from '../api.js';

export default function AutomationView({ onStatusChange }) {
  const [apps, setApps] = useState([]);
  const [appSearch, setAppSearch] = useState('');
  const [scanning, setScanning] = useState(false);
  const [workflows, setWorkflows] = useState([]);
  const [schedules, setSchedules] = useState([]);
  const [jobName, setJobName] = useState('');
  const [jobCmd, setJobCmd] = useState('');
  const [jobInterval, setJobInterval] = useState(60);
  const [notice, setNotice] = useState('');

  const load = async () => {
    const [a, w, s] = await Promise.all([api.apps(), api.workflows(), api.schedules()]);
    setApps(a.apps || []);
    setWorkflows(w.workflows || []);
    setSchedules(s.tasks || []);
  };

  useEffect(() => {
    load();
  }, []);

  const launchApp = async (key) => {
    const res = await api.openApp(key);
    setNotice(res.message || res.error || 'Done.');
    onStatusChange?.();
  };

  const rescanApps = async () => {
    setScanning(true);
    try {
      const res = await api.rescanApps();
      setApps(res.apps || []);
      setNotice(res.message || 'Rescanned desktop & Start Menu apps.');
      onStatusChange?.();
    } finally {
      setScanning(false);
    }
  };

  const filteredApps = apps.filter((a) => {
    const q = appSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      a.display_name.toLowerCase().includes(q) ||
      a.key.toLowerCase().includes(q) ||
      (a.source || '').toLowerCase().includes(q)
    );
  });

  const runWf = async (id) => {
    const res = await api.runWorkflow(id);
    setNotice(`Workflow "${res.workflow?.name}" executed (${res.steps?.length || 0} step(s)).`);
    onStatusChange?.();
  };

  const addSchedule = async () => {
    if (!jobName.trim() || !jobCmd.trim()) return;
    await api.createSchedule({
      name: jobName.trim(),
      command: jobCmd.trim(),
      interval_minutes: Number(jobInterval) || 60,
    });
    setJobName('');
    setJobCmd('');
    setNotice('Scheduled task created.');
    load();
  };

  const toggleJob = async (job) => {
    await api.toggleSchedule(job.id, !job.enabled);
    load();
  };

  const deleteJob = async (id) => {
    await api.deleteSchedule(id);
    load();
  };

  return (
    <div className="view-scroll stack">
      <div className="row-between">
        <div>
          <h2 style={{ fontSize: 18 }}>Desktop Apps, Workflows &amp; Scheduler</h2>
          <p className="muted">Launch allowlisted Windows apps, trigger multi-step workflows, and manage recurring tasks.</p>
        </div>
        <button className="btn btn-sm" onClick={load}><RefreshCw size={14} /> Refresh</button>
      </div>

      {notice && <div className="pill accent" style={{ alignSelf: 'flex-start' }}>{notice}</div>}

      <div className="card stack">
        <div className="row-between">
          <h3 className="row"><AppWindow size={16} /> Desktop &amp; Start Menu Applications ({filteredApps.length}/{apps.length})</h3>
          <button className="btn btn-sm" onClick={rescanApps} disabled={scanning}>
            <RefreshCw size={13} /> {scanning ? 'Scanning...' : 'Rescan PC Apps'}
          </button>
        </div>
        <div className="row">
          <Search size={15} color="var(--text-muted)" />
          <input
            className="input"
            placeholder="Filter installed apps (e.g. Spotify, Chrome, Word, Discord, VS Code)..."
            value={appSearch}
            onChange={(e) => setAppSearch(e.target.value)}
          />
        </div>
        <div className="grid-3" style={{ maxHeight: 340, overflowY: 'auto' }}>
          {filteredApps.slice(0, 120).map((app) => (
            <div key={app.key} className="card row-between" style={{ padding: 12, background: 'var(--bg-elev)' }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{app.display_name}</div>
                <div className="dim">
                  {app.source === 'builtin' ? 'Built-in' : app.source === 'desktop' ? 'Desktop' : 'Start Menu'}
                  {!app.installed ? ' · Missing' : ''}
                </div>
              </div>
              <button className="btn btn-sm" disabled={!app.installed} onClick={() => launchApp(app.key)}>
                <Play size={12} /> Open
              </button>
            </div>
          ))}
          {filteredApps.length === 0 && (
            <div className="muted">No matching apps found. Try clicking &quot;Rescan PC Apps&quot;.</div>
          )}
        </div>
      </div>

      <div className="card stack">
        <h3>Multi-Step Workflows</h3>
        <div className="grid-3">
          {workflows.map((wf) => (
            <div key={wf.id} className="card stack" style={{ background: 'var(--bg-elev)', gap: 8 }}>
              <div style={{ fontWeight: 600 }}>{wf.name}</div>
              <div className="muted">{wf.description}</div>
              <div className="dim">{wf.steps?.length || 0} step(s)</div>
              <button className="btn btn-primary btn-sm" style={{ alignSelf: 'flex-start' }} onClick={() => runWf(wf.id)}>
                <Play size={12} /> Run Workflow
              </button>
            </div>
          ))}
        </div>
      </div>

      <div className="card stack">
        <h3 className="row"><Clock size={16} /> Background Scheduled Tasks</h3>
        <div className="grid-3">
          <input className="input" placeholder="Task name (e.g. Morning Briefing)" value={jobName} onChange={(e) => setJobName(e.target.value)} />
          <input className="input" placeholder="Command (e.g. Prepare my day)" value={jobCmd} onChange={(e) => setJobCmd(e.target.value)} />
          <div className="row">
            <input className="input" type="number" min={1} style={{ width: 95 }} value={jobInterval} onChange={(e) => setJobInterval(e.target.value)} />
            <span className="dim">min</span>
            <button className="btn btn-primary btn-sm" onClick={addSchedule}><Plus size={13} /> Add</button>
          </div>
        </div>
        {schedules.length > 0 ? (
          <table className="table">
            <thead><tr><th>Name</th><th>Command</th><th>Every</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {schedules.map((j) => (
                <tr key={j.id}>
                  <td>{j.name}</td>
                  <td><span className="code-inline">{j.command}</span></td>
                  <td>{j.interval_minutes}m</td>
                  <td><span className={`pill ${j.enabled ? 'success' : ''}`}>{j.enabled ? 'Active' : 'Paused'}</span></td>
                  <td className="row">
                    <button className="btn btn-sm" onClick={() => toggleJob(j)}>{j.enabled ? 'Pause' : 'Resume'}</button>
                    <button className="btn btn-danger btn-sm" onClick={() => deleteJob(j.id)}><Trash2 size={12} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="muted">No scheduled background tasks yet.</div>
        )}
      </div>
    </div>
  );
}
