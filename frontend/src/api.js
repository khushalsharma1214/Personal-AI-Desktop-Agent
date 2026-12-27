const API_BASE = '/api';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.error || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  status: () => request('/status'),
  chat: (message, conversation_id) =>
    request('/chat', {
      method: 'POST',
      body: JSON.stringify({ message, conversation_id }),
    }),
  conversations: () => request('/conversations'),
  messages: (cid) => request(`/conversations/${cid}/messages`),
  deleteConversation: (cid) => request(`/conversations/${cid}`, { method: 'DELETE' }),
  confirmations: () => request('/confirmations'),
  decideConfirmation: (id, approved) =>
    request(`/confirmations/${id}/decide`, {
      method: 'POST',
      body: JSON.stringify({ approved }),
    }),
  apps: () => request('/apps'),
  rescanApps: () => request('/apps/rescan', { method: 'POST' }),
  openApp: (key) => request(`/apps/${key}/open`, { method: 'POST' }),
  windows: () => request('/windows'),
  emails: (limit = 10) => request(`/emails?limit=${limit}`),
  drafts: () => request('/emails/drafts'),
  createDraft: (draft) =>
    request('/emails/drafts', { method: 'POST', body: JSON.stringify(draft) }),
  sendEmail: (draft) =>
    request('/emails/send', { method: 'POST', body: JSON.stringify(draft) }),
  calendar: (days = 7) => request(`/calendar?days=${days}`),
  files: (directory) =>
    request(directory ? `/files?directory=${encodeURIComponent(directory)}` : '/files'),
  searchFiles: (q) => request(`/files/search?q=${encodeURIComponent(q)}`),
  createDocument: (filename, content) =>
    request('/files/document', {
      method: 'POST',
      body: JSON.stringify({ filename, content }),
    }),
  createFolder: (folder_path) =>
    request('/files/folder', {
      method: 'POST',
      body: JSON.stringify({ folder_path }),
    }),
  organizePreview: () => request('/files/organize-preview'),
  organizeRequest: () => request('/files/organize', { method: 'POST' }),
  memory: () => request('/memory'),
  setPreference: (key, value) =>
    request('/memory/preferences', {
      method: 'POST',
      body: JSON.stringify({ key, value }),
    }),
  deletePreference: (key) =>
    request(`/memory/preferences/${encodeURIComponent(key)}`, { method: 'DELETE' }),
  workflows: () => request('/workflows'),
  runWorkflow: (id) => request(`/workflows/${id}/run`, { method: 'POST' }),
  createWorkflow: (wf) =>
    request('/workflows', { method: 'POST', body: JSON.stringify(wf) }),
  schedules: () => request('/schedules'),
  createSchedule: (task) =>
    request('/schedules', { method: 'POST', body: JSON.stringify(task) }),
  toggleSchedule: (id, enabled) =>
    request(`/schedules/${id}/toggle?enabled=${enabled}`, { method: 'POST' }),
  deleteSchedule: (id) => request(`/schedules/${id}`, { method: 'DELETE' }),
  updateLLMSettings: (payload) =>
    request('/settings/llm', { method: 'POST', body: JSON.stringify(payload) }),
  addApprovedDir: (path) =>
    request('/settings/approved-dirs', { method: 'POST', body: JSON.stringify({ path }) }),
  removeApprovedDir: (path) =>
    request(`/settings/approved-dirs?path=${encodeURIComponent(path)}`, { method: 'DELETE' }),
};
