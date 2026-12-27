import React from 'react';
import {
  Bot,
  Mail,
  FolderOpen,
  Workflow,
  Brain,
  Settings,
  Cpu,
} from 'lucide-react';

const NAV_ITEMS = [
  { id: 'chat', label: 'Assistant', icon: Bot },
  { id: 'email', label: 'Email & Schedule', icon: Mail },
  { id: 'files', label: 'Files', icon: FolderOpen },
  { id: 'automation', label: 'Automations', icon: Workflow },
  { id: 'memory', label: 'Memory & Audit', icon: Brain },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({ activeTab, onSelect, status }) {
  const activeProvider = status?.llm?.active_provider || 'offline';
  const pendingCount = status?.pending_confirmations || 0;

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-orb">
          <Cpu size={20} />
        </div>
        <div>
          <h1>JARVIS</h1>
          <span>Personal AI Desktop Agent</span>
        </div>
      </div>

      <nav className="nav-list">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            className={`nav-item ${activeTab === id ? 'active' : ''}`}
            onClick={() => onSelect(id)}
          >
            <Icon size={16} />
            <span>{label}</span>
            {id === 'chat' && pendingCount > 0 && (
              <span className="nav-badge">{pendingCount}</span>
            )}
          </button>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="row">
          <span className={`status-dot ${status ? 'online' : 'offline'}`} />
          <strong>{status ? 'Backend Connected' : 'Connecting...'}</strong>
        </div>
        <div className="muted">
          Brain: <span className="code-inline">{activeProvider}</span>
        </div>
        <div className="dim">
          Mode: {status?.llm?.mode || 'auto'} · Security Gate Active
        </div>
      </div>
    </aside>
  );
}
