import React, { useEffect, useState } from 'react';
import { Folder, FileText, Search, FolderPlus, FilePlus, Sparkles, RefreshCw } from 'lucide-react';
import { api } from '../api.js';

function formatBytes(bytes) {
  if (!bytes) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function FilesView({ onStatusChange }) {
  const [data, setData] = useState(null);
  const [query, setQuery] = useState('');
  const [matches, setMatches] = useState(null);
  const [newFolder, setNewFolder] = useState('');
  const [newDocName, setNewDocName] = useState('');
  const [newDocContent, setNewDocContent] = useState('');
  const [preview, setPreview] = useState(null);
  const [notice, setNotice] = useState('');

  const load = async (dir) => {
    const res = await api.files(dir);
    setData(res);
    setMatches(null);
  };

  useEffect(() => {
    load();
  }, []);

  const doSearch = async (e) => {
    e.preventDefault();
    if (!query.trim()) {
      setMatches(null);
      return;
    }
    const res = await api.searchFiles(query.trim());
    setMatches(res.matches || []);
  };

  const makeFolder = async () => {
    if (!newFolder.trim()) return;
    const res = await api.createFolder(newFolder.trim());
    setNotice(res.message);
    setNewFolder('');
    load();
  };

  const makeDoc = async () => {
    if (!newDocName.trim()) return;
    const res = await api.createDocument(newDocName.trim(), newDocContent);
    setNotice(res.message);
    setNewDocName('');
    setNewDocContent('');
    load();
  };

  const previewOrganize = async () => {
    const res = await api.organizePreview();
    setPreview(res.plan || []);
  };

  const requestOrganize = async () => {
    const res = await api.organizeRequest();
    setNotice(res.message || 'Organization queued for approval in Assistant tab.');
    setPreview(null);
    onStatusChange?.();
  };

  const displayItems = matches !== null ? matches : data?.items || [];

  return (
    <div className="view-scroll stack">
      <div className="row-between">
        <div>
          <h2 style={{ fontSize: 18 }}>Intelligent File Management</h2>
          <p className="muted">Strictly sandboxed to approved directories. Moves and deletions require confirmation.</p>
        </div>
        <div className="row">
          <button className="btn btn-sm" onClick={previewOrganize}><Sparkles size={14} /> Preview Organize</button>
          <button className="btn btn-sm" onClick={() => load()}><RefreshCw size={14} /> Refresh</button>
        </div>
      </div>

      {notice && <div className="pill accent" style={{ alignSelf: 'flex-start' }}>{notice}</div>}

      <div className="card stack" style={{ gap: 10 }}>
        <form className="row" onSubmit={doSearch}>
          <Search size={15} color="var(--text-muted)" />
          <input className="input" placeholder="Search approved directories (e.g. dbms, notes, report)..." value={query} onChange={(e) => setQuery(e.target.value)} />
          <button className="btn btn-primary btn-sm" type="submit">Search</button>
        </form>
        <div className="dim">
          Active directory: <span className="code-inline">{data?.directory || 'Loading...'}</span>
        </div>
      </div>

      {preview && (
        <div className="card stack" style={{ borderColor: 'var(--border-strong)' }}>
          <div className="row-between">
            <h3>Organization Preview ({preview.length} file(s))</h3>
            <div className="row">
              <button className="btn btn-sm" onClick={() => setPreview(null)}>Cancel</button>
              <button className="btn btn-primary btn-sm" onClick={requestOrganize}>Queue Organize (Confirm)</button>
            </div>
          </div>
          {preview.length === 0 ? (
            <div className="muted">No loose files to organize at root level.</div>
          ) : (
            <table className="table">
              <thead><tr><th>File</th><th>Category Folder</th></tr></thead>
              <tbody>
                {preview.map((p, i) => (
                  <tr key={i}><td>{p.file}</td><td><span className="pill accent">{p.category}</span></td></tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      <div className="card">
        <table className="table">
          <thead>
            <tr><th>Name</th><th>Type</th><th>Size</th><th>Modified</th></tr>
          </thead>
          <tbody>
            {displayItems.map((item) => (
              <tr key={item.path}>
                <td className="row">
                  {item.is_dir ? <Folder size={15} color="var(--accent)" /> : <FileText size={15} color="var(--text-muted)" />}
                  <span>{item.name}</span>
                </td>
                <td>{item.is_dir ? 'Folder' : item.extension || 'File'}</td>
                <td className="muted">{item.is_dir ? '—' : formatBytes(item.size_bytes)}</td>
                <td className="dim">{item.modified_at?.slice(0, 19).replace('T', ' ')}</td>
              </tr>
            ))}
            {displayItems.length === 0 && (
              <tr><td colSpan={4} className="muted">No files found.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="grid-2">
        <div className="card stack" style={{ gap: 10 }}>
          <h3 className="row"><FolderPlus size={15} /> Create Folder</h3>
          <input className="input" placeholder="e.g. Assignments/DBMS" value={newFolder} onChange={(e) => setNewFolder(e.target.value)} />
          <button className="btn btn-sm" style={{ alignSelf: 'flex-start' }} onClick={makeFolder}>Create Folder</button>
        </div>

        <div className="card stack" style={{ gap: 10 }}>
          <h3 className="row"><FilePlus size={15} /> Create Document</h3>
          <input className="input" placeholder="e.g. notes.md or demo.py" value={newDocName} onChange={(e) => setNewDocName(e.target.value)} />
          <textarea className="textarea" rows={2} placeholder="File contents..." value={newDocContent} onChange={(e) => setNewDocContent(e.target.value)} />
          <button className="btn btn-sm" style={{ alignSelf: 'flex-start' }} onClick={makeDoc}>Create File</button>
        </div>
      </div>
    </div>
  );
}
