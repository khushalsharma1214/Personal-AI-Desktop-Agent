import React, { useEffect, useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { api } from './api.js';
import Sidebar from './components/Sidebar.jsx';
import ChatView from './components/ChatView.jsx';
import EmailView from './components/EmailView.jsx';
import FilesView from './components/FilesView.jsx';
import AutomationView from './components/AutomationView.jsx';
import MemoryView from './components/MemoryView.jsx';
import SettingsView from './components/SettingsView.jsx';

const TITLES = {
  chat: 'AI Command Center',
  email: 'Email & Calendar Intelligence',
  files: 'Sandboxed File Manager',
  automation: 'Desktop Automation & Workflows',
  memory: 'Persistent Memory & Audit Log',
  settings: 'Settings & Security Policy',
};

export default function App() {
  const [activeTab, setActiveTab] = useState('chat');
  const [status, setStatus] = useState(null);

  const refreshStatus = async () => {
    try {
      const s = await api.status();
      setStatus(s);
    } catch {
      setStatus(null);
    }
  };

  useEffect(() => {
    refreshStatus();
    const timer = setInterval(refreshStatus, 15000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="app-shell">
      <Sidebar activeTab={activeTab} onSelect={setActiveTab} status={status} />
      <main className="main-pane">
        <header className="topbar">
          <div className="topbar-title">
            <span>{TITLES[activeTab]}</span>
            <span className="pill accent">
              {status?.llm?.active_provider ? `LLM: ${status.llm.active_provider}` : 'Connecting...'}
            </span>
          </div>
          <div className="row">
            <span className="pill success">
              <ShieldCheck size={12} /> No Arbitrary Shell Execution
            </span>
          </div>
        </header>

        {activeTab === 'chat' && <ChatView onStatusChange={refreshStatus} />}
        {activeTab === 'email' && <EmailView onStatusChange={refreshStatus} />}
        {activeTab === 'files' && <FilesView onStatusChange={refreshStatus} />}
        {activeTab === 'automation' && <AutomationView onStatusChange={refreshStatus} />}
        {activeTab === 'memory' && <MemoryView />}
        {activeTab === 'settings' && <SettingsView status={status} onStatusChange={refreshStatus} />}
      </main>
    </div>
  );
}
