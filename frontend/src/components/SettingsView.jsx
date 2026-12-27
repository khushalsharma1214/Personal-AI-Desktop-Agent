import React, { useEffect, useState } from 'react';
import { Cpu, Shield, Plus, Trash2, CheckCircle2, XCircle, Save } from 'lucide-react';
import { api } from '../api.js';

export default function SettingsView({ status, onStatusChange }) {
  const [mode, setMode] = useState('auto');
  const [openaiKey, setOpenaiKey] = useState('');
  const [openaiModel, setOpenaiModel] = useState('gpt-4o-mini');
  const [ollamaUrl, setOllamaUrl] = useState('http://127.0.0.1:11434');
  const [ollamaModel, setOllamaModel] = useState('llama3.1:8b');
  const [confirmDesktop, setConfirmDesktop] = useState(true);
  const [allowDiscoveredApps, setAllowDiscoveredApps] = useState(true);
  const [demoData, setDemoData] = useState(true);
  const [newDir, setNewDir] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    if (!status) return;
    setMode(status.llm?.mode || 'auto');
    setOpenaiModel(status.llm?.openai_model || 'gpt-4o-mini');
    setOllamaModel(status.llm?.ollama_model || 'llama3.1:8b');
    setConfirmDesktop(Boolean(status.security?.confirm_desktop_input));
    setAllowDiscoveredApps(status.security?.allow_discovered_apps !== false);
    setDemoData(Boolean(status.security?.enable_demo_data));
  }, [status]);

  const saveSettings = async () => {
    const res = await api.updateLLMSettings({
      mode,
      openai_api_key: openaiKey || undefined,
      openai_model: openaiModel,
      ollama_base_url: ollamaUrl,
      ollama_model: ollamaModel,
      confirm_desktop_input: confirmDesktop,
      allow_discovered_apps: allowDiscoveredApps,
      enable_demo_data: demoData,
    });
    setOpenaiKey('');
    setNotice(`Saved! Active provider: ${res.llm?.active_provider}${res.key_storage ? ` (key stored in ${res.key_storage})` : ''}`);
    onStatusChange?.();
  };

  const addDir = async () => {
    if (!newDir.trim()) return;
    try {
      await api.addApprovedDir(newDir.trim());
      setNewDir('');
      setNotice('Added approved directory.');
      onStatusChange?.();
    } catch (err) {
      setNotice(`Error: ${err.message}`);
    }
  };

  const removeDir = async (dir) => {
    await api.removeApprovedDir(dir);
    onStatusChange?.();
  };

  const Badge = ({ ok, label }) => (
    <span className={`pill ${ok ? 'success' : 'warn'}`}>
      {ok ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
      {label}
    </span>
  );

  return (
    <div className="view-scroll stack">
      <div>
        <h2 style={{ fontSize: 18 }}>Settings, Hybrid AI &amp; Security Policy</h2>
        <p className="muted">Configure local/cloud LLMs, approved directories, and verify optional integration readiness.</p>
      </div>

      {notice && <div className="pill accent" style={{ alignSelf: 'flex-start' }}>{notice}</div>}

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <div className="card stack" style={{ gap: 12 }}>
          <h3 className="row"><Cpu size={16} /> Hybrid AI Brain</h3>
          <div>
            <label className="dim">Routing Mode</label>
            <select className="select" value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="auto">Auto (Local Ollama → Cloud OpenAI → Offline Planner)</option>
              <option value="ollama">Local Only (Ollama)</option>
              <option value="openai">Cloud Only (OpenAI API)</option>
              <option value="offline">Offline Rule Planner (Zero API keys)</option>
            </select>
          </div>
          <div>
            <label className="dim">OpenAI API Key {status?.security?.openai_key_masked ? `(current: ${status.security.openai_key_masked})` : '(not set)'}</label>
            <input className="input" type="password" placeholder="sk-... (never shown back in plaintext)" value={openaiKey} onChange={(e) => setOpenaiKey(e.target.value)} />
          </div>
          <div className="grid-2">
            <div>
              <label className="dim">OpenAI Model</label>
              <input className="input" value={openaiModel} onChange={(e) => setOpenaiModel(e.target.value)} />
            </div>
            <div>
              <label className="dim">Ollama Model</label>
              <input className="input" value={ollamaModel} onChange={(e) => setOllamaModel(e.target.value)} />
            </div>
          </div>
          <div>
            <label className="dim">Ollama URL</label>
            <input className="input" value={ollamaUrl} onChange={(e) => setOllamaUrl(e.target.value)} />
          </div>
          <label className="row muted" style={{ cursor: 'pointer' }}>
            <input type="checkbox" checked={allowDiscoveredApps} onChange={(e) => setAllowDiscoveredApps(e.target.checked)} />
            Allow launching all discovered Desktop &amp; Start Menu apps (restricted shell/admin tools stay blocked)
          </label>
          <label className="row muted" style={{ cursor: 'pointer' }}>
            <input type="checkbox" checked={confirmDesktop} onChange={(e) => setConfirmDesktop(e.target.checked)} />
            Require confirmation before keyboard typing / hotkeys / mouse clicks
          </label>
          <label className="row muted" style={{ cursor: 'pointer' }}>
            <input type="checkbox" checked={demoData} onChange={(e) => setDemoData(e.target.checked)} />
            Enable clearly-labeled demo data for Email &amp; Calendar before OAuth setup
          </label>
          <button className="btn btn-primary btn-sm" style={{ alignSelf: 'flex-start' }} onClick={saveSettings}>
            <Save size={14} /> Save Settings
          </button>
        </div>

        <div className="stack">
          <div className="card stack" style={{ gap: 10 }}>
            <h3 className="row"><Shield size={16} /> Approved File Directories</h3>
            <div className="row">
              <input className="input" placeholder="e.g. C:\Users\You\Documents\JARVIS" value={newDir} onChange={(e) => setNewDir(e.target.value)} />
              <button className="btn btn-primary btn-sm" onClick={addDir}><Plus size={14} /></button>
            </div>
            {(status?.security?.approved_dirs || []).map((dir, i) => (
              <div key={dir} className="row-between card" style={{ padding: '8px 12px', background: 'var(--bg-elev)' }}>
                <span className="code-inline" style={{ wordBreak: 'break-all' }}>{dir}</span>
                {i > 0 ? (
                  <button className="btn btn-danger btn-sm" onClick={() => removeDir(dir)}><Trash2 size={12} /></button>
                ) : (
                  <span className="pill accent">Default</span>
                )}
              </div>
            ))}
          </div>

          <div className="card stack" style={{ gap: 10 }}>
            <h3>Integration Readiness</h3>
            <div className="row-between"><span>Local Ollama Server</span><Badge ok={status?.llm?.ollama_available} label={status?.llm?.ollama_available ? 'Online' : 'Offline'} /></div>
            <div className="row-between"><span>OpenAI Cloud Key</span><Badge ok={status?.llm?.openai_configured} label={status?.llm?.openai_configured ? 'Configured' : 'Not set'} /></div>
            <div className="row-between"><span>Discovered Desktop Apps</span><Badge ok={(status?.security?.discovered_app_count || 0) > 0} label={`${status?.security?.discovered_app_count || 0} apps`} /></div>
            <div className="row-between"><span>Win32 Window Control</span><Badge ok={status?.desktop?.win32_windows} label={status?.desktop?.win32_windows ? 'Ready' : 'Non-Windows'} /></div>
            <div className="row-between"><span>PyAutoGUI (Type/Click)</span><Badge ok={status?.desktop?.pyautogui} label={status?.desktop?.pyautogui ? 'Installed' : 'Optional'} /></div>
            <div className="row-between"><span>Playwright Browser</span><Badge ok={status?.browser?.playwright_installed} label={status?.browser?.playwright_installed ? 'Installed' : 'Optional'} /></div>
            <div className="row-between"><span>Whisper Local STT</span><Badge ok={status?.voice?.whisper_installed} label={status?.voice?.whisper_installed ? 'Installed' : 'Browser STT Active'} /></div>
            <div className="row-between"><span>Gmail / Calendar OAuth</span><Badge ok={status?.email?.oauth_authenticated} label={status?.email?.oauth_authenticated ? 'Connected' : status?.email?.mode || 'Demo'} /></div>
            <div className="row-between"><span>OS Keyring Secrets</span><Badge ok={status?.security?.keyring_available} label={status?.security?.keyring_available ? 'Available' : 'Session Env'} /></div>
          </div>
        </div>
      </div>
    </div>
  );
}
