import React, { useEffect, useState } from 'react';
import { Mail, Calendar, Send, FileEdit, RefreshCw, AlertCircle } from 'lucide-react';
import { api } from '../api.js';

export default function EmailView({ onStatusChange }) {
  const [emailData, setEmailData] = useState(null);
  const [calendarData, setCalendarData] = useState(null);
  const [drafts, setDrafts] = useState([]);
  const [to, setTo] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [notice, setNotice] = useState('');

  const load = async () => {
    const [e, c, d] = await Promise.all([api.emails(10), api.calendar(7), api.drafts()]);
    setEmailData(e);
    setCalendarData(c);
    setDrafts(d.drafts || []);
  };

  useEffect(() => {
    load();
  }, []);

  const replyTo = (mail) => {
    const match = mail.from.match(/<([^>]+)>/);
    setTo(match ? match[1] : mail.from);
    setSubject(`Re: ${mail.subject}`);
    setBody(`Hi,\n\nThanks for your email regarding "${mail.subject}".\n\nBest regards,`);
    setNotice('Loaded reply draft into composer below.');
  };

  const saveDraft = async () => {
    if (!to || !subject) return;
    const res = await api.createDraft({ to, subject, body });
    setNotice(res.message || 'Draft saved.');
    await load();
  };

  const requestSend = async () => {
    if (!to || !subject) return;
    const res = await api.sendEmail({ to, subject, body });
    setNotice(res.message || 'Send request queued for approval in Assistant tab.');
    onStatusChange?.();
  };

  const priorityClass = (p) =>
    p === 'high' ? 'danger' : p === 'medium' ? 'warn' : p === 'low' ? '' : 'accent';

  return (
    <div className="view-scroll stack">
      <div className="row-between">
        <div>
          <h2 style={{ fontSize: 18 }}>Smart Email Briefing &amp; Schedule</h2>
          <p className="muted">Priority categorization, deadline extraction, meeting detection, and approval-gated sending.</p>
        </div>
        <button className="btn btn-sm" onClick={load}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {emailData?.is_demo && (
        <div className="card row" style={{ borderColor: 'rgba(56,189,248,0.35)', background: 'var(--accent-soft)' }}>
          <AlertCircle size={16} color="var(--accent)" />
          <span className="muted" style={{ color: 'var(--text)' }}>
            Showing <strong>DEMO DATA</strong>. Place Google OAuth <span className="code-inline">credentials.json</span> in the project root and install optional Google libraries to connect your real Gmail &amp; Calendar.
          </span>
        </div>
      )}

      {notice && <div className="pill accent" style={{ alignSelf: 'flex-start' }}>{notice}</div>}

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <div className="stack">
          <div className="row-between">
            <h3 className="row"><Mail size={16} /> Inbox Briefing ({emailData?.total || 0})</h3>
            <div className="row">
              <span className="pill danger">{emailData?.high_priority_count || 0} High</span>
              <span className="pill accent">{emailData?.unread_count || 0} Unread</span>
            </div>
          </div>
          {(emailData?.emails || []).map((mail) => (
            <div key={mail.id} className="card stack" style={{ gap: 8 }}>
              <div className="row-between">
                <span className={`pill ${priorityClass(mail.priority)}`}>
                  {mail.priority.toUpperCase()}
                </span>
                <div className="row">
                  {mail.is_meeting && <span className="pill warn">Meeting</span>}
                  {mail.unread && <span className="pill accent">Unread</span>}
                </div>
              </div>
              <div style={{ fontWeight: 600 }}>{mail.subject}</div>
              <div className="dim">From: {mail.from}</div>
              <div className="muted">{mail.summary}</div>
              {mail.deadlines?.length > 0 && (
                <div className="dim">Deadlines: <strong>{mail.deadlines.join(', ')}</strong></div>
              )}
              {mail.action_items?.length > 0 && (
                <div className="dim">Action item: {mail.action_items[0]}</div>
              )}
              <button className="btn btn-sm" style={{ alignSelf: 'flex-start' }} onClick={() => replyTo(mail)}>
                <FileEdit size={13} /> Draft Reply
              </button>
            </div>
          ))}
        </div>

        <div className="stack">
          <h3 className="row"><Calendar size={16} /> Upcoming Schedule ({calendarData?.count || 0})</h3>
          {(calendarData?.events || []).map((ev) => (
            <div key={ev.id} className="card">
              <div style={{ fontWeight: 600 }}>{ev.title}</div>
              <div className="muted" style={{ marginTop: 4 }}>{ev.start}</div>
              <div className="dim">Location: {ev.location || 'TBD'}</div>
            </div>
          ))}

          <div className="card stack" style={{ gap: 10 }}>
            <h3>Reply / Compose (Send Requires Approval)</h3>
            <input className="input" placeholder="To (email address)" value={to} onChange={(e) => setTo(e.target.value)} />
            <input className="input" placeholder="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
            <textarea className="textarea" rows={4} placeholder="Message body..." value={body} onChange={(e) => setBody(e.target.value)} />
            <div className="row">
              <button className="btn btn-sm" onClick={saveDraft}><FileEdit size={13} /> Save Draft</button>
              <button className="btn btn-primary btn-sm" onClick={requestSend}><Send size={13} /> Queue Send (Confirm)</button>
            </div>
            {drafts.length > 0 && (
              <div className="dim">Saved drafts in session: {drafts.length}</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
