import React, { useEffect, useRef, useState } from 'react';
import { Mic, MicOff, Send, Volume2, VolumeX, Plus, Trash2, Sparkles, CheckCircle2, AlertTriangle } from 'lucide-react';
import { api } from '../api.js';
import ConfirmCard from './ConfirmCard.jsx';

const QUICK_PROMPTS = [
  'Prepare my day',
  'Check my emails',
  'List files',
  'Open Notepad',
  'Open VS Code and create a new Python file',
  'Show my calendar',
];

function renderSimpleMarkdown(text) {
  const parts = String(text || '').split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <span key={idx} className="code-inline">
          {part.slice(1, -1)}
        </span>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export default function ChatView({ onStatusChange }) {
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [pendingConfirmations, setPendingConfirmations] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceInterim, setVoiceInterim] = useState('');
  const [voiceStatus, setVoiceStatus] = useState('');
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [error, setError] = useState('');
  const bottomRef = useRef(null);
  const recognitionRef = useRef(null);
  const finalTranscriptRef = useRef('');

  const loadConversations = async () => {
    const res = await api.conversations();
    setConversations(res.conversations || []);
  };

  const loadPending = async () => {
    const res = await api.confirmations();
    setPendingConfirmations(res.confirmations || []);
  };

  const loadMessages = async (cid) => {
    if (!cid) {
      setMessages([]);
      return;
    }
    const res = await api.messages(cid);
    setMessages(res.messages || []);
  };

  useEffect(() => {
    loadConversations();
    loadPending();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, pendingConfirmations]);

  const speak = (text) => {
    if (!ttsEnabled || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const cleaned = String(text || '').replace(/[*`#]/g, '').slice(0, 320);
    const utter = new SpeechSynthesisUtterance(cleaned);
    utter.rate = 1.03;
    window.speechSynthesis.speak(utter);
  };

  const sendMessage = async (overrideText) => {
    const text = (overrideText ?? input).trim();
    if (!text || sending) return;
    setError('');
    setInput('');
    setSending(true);
    const optimistic = {
      id: `temp-${Date.now()}`,
      role: 'user',
      content: text,
      metadata: {},
    };
    setMessages((prev) => [...prev, optimistic]);
    try {
      const res = await api.chat(text, activeId);
      setActiveId(res.conversation_id);
      await loadMessages(res.conversation_id);
      await loadConversations();
      await loadPending();
      onStatusChange?.();
      if (res.message?.content) speak(res.message.content);
    } catch (err) {
      setError(err.message);
      setMessages((prev) => prev.filter((m) => m.id !== optimistic.id));
    } finally {
      setSending(false);
    }
  };

  const handleDecide = async (confId, approved) => {
    await api.decideConfirmation(confId, approved);
    await loadPending();
    if (activeId) await loadMessages(activeId);
    onStatusChange?.();
  };

  const startNewChat = () => {
    setActiveId(null);
    setMessages([]);
    setError('');
  };

  const selectConversation = async (cid) => {
    setActiveId(cid);
    await loadMessages(cid);
  };

  const removeConversation = async (e, cid) => {
    e.stopPropagation();
    await api.deleteConversation(cid);
    if (activeId === cid) startNewChat();
    await loadConversations();
  };

  const toggleVoice = async () => {
    setError('');
    setVoiceStatus('');

    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      setVoiceInterim('');
      return;
    }

    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      setError(
        'Voice input (Web Speech API) is not supported in this browser. Open http://localhost:8000 in Google Chrome or Microsoft Edge.'
      );
      return;
    }

    // Request microphone permission first so failures give a clear, immediate message
    if (navigator.mediaDevices?.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        stream.getTracks().forEach((t) => t.stop());
      } catch (permErr) {
        const name = permErr?.name || '';
        if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
          setError(
            'Microphone permission denied. Click the lock/site-settings icon next to the address bar, allow Microphone, and check Windows Settings → Privacy & Security → Microphone.'
          );
        } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
          setError('No microphone detected. Please connect or enable a microphone in Windows Sound settings.');
        } else {
          setError(`Could not access microphone: ${permErr?.message || name || 'unknown error'}`);
        }
        return;
      }
    }

    const rec = new SpeechRec();
    rec.lang = navigator.language || 'en-US';
    rec.continuous = false;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    finalTranscriptRef.current = '';

    rec.onstart = () => {
      setListening(true);
      setVoiceInterim('');
      setVoiceStatus('Listening… speak your command now.');
    };

    rec.onresult = (event) => {
      let interim = '';
      let finalText = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const chunk = event.results[i][0]?.transcript || '';
        if (event.results[i].isFinal) {
          finalText += chunk;
        } else {
          interim += chunk;
        }
      }
      if (finalText) {
        finalTranscriptRef.current += `${finalText} `;
      }
      const preview = (finalTranscriptRef.current + interim).trim();
      setVoiceInterim(preview);
      setInput(preview);
    };

    rec.onerror = (event) => {
      const code = event?.error || 'unknown';
      const messages = {
        'not-allowed':
          'Microphone blocked by browser. Allow Microphone for http://localhost:8000 in site settings and Windows Privacy settings.',
        'service-not-allowed':
          'Speech recognition service was blocked by browser policy. Try Google Chrome or Microsoft Edge.',
        'audio-capture':
          'No microphone could capture audio. Check your default input device in Windows Sound settings.',
        'no-speech':
          'No speech detected. Click the mic icon again and speak clearly into your microphone.',
        network:
          'Browser speech recognition could not reach the speech server (network/firewall or Brave Shields blocking it). Try Chrome or Edge with normal internet access.',
        aborted: 'Voice capture stopped.',
      };
      setListening(false);
      setVoiceStatus('');
      setVoiceInterim('');
      if (code !== 'aborted') {
        setError(messages[code] || `Voice recognition error: ${code}`);
      }
    };

    rec.onend = () => {
      setListening(false);
      setVoiceStatus('');
      const spoken = finalTranscriptRef.current.trim();
      setVoiceInterim('');
      finalTranscriptRef.current = '';
      if (spoken) {
        sendMessage(spoken);
      }
    };

    recognitionRef.current = rec;
    try {
      rec.start();
    } catch (startErr) {
      setListening(false);
      setError(`Could not start voice recognition: ${startErr?.message || startErr}`);
    }
  };

  return (
    <div className="chat-layout">
      <section className="chat-main">
        <div className="chat-messages">
          {messages.length === 0 && (
            <div className="empty-state">
              <div className="brand-orb" style={{ width: 52, height: 52, borderRadius: 16 }}>
                <Sparkles size={26} />
              </div>
              <h2 style={{ fontSize: 20 }}>Good day. How can I assist?</h2>
              <p className="muted">
                JARVIS can automate approved Windows apps, manage sandboxed files, analyze emails &amp; schedule, run multi-step workflows, and remember your preferences.
              </p>
              <div className="row" style={{ flexWrap: 'wrap', justifyContent: 'center', marginTop: 8 }}>
                {QUICK_PROMPTS.map((q) => (
                  <button key={q} className="btn btn-sm" onClick={() => sendMessage(q)}>
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg) => {
            const steps = msg.metadata?.steps || [];
            return (
              <div key={msg.id} className={`msg ${msg.role}`}>
                <div>{renderSimpleMarkdown(msg.content)}</div>
                {steps.length > 0 && (
                  <div className="step-chips">
                    {steps.map((s, i) => (
                      <span
                        key={i}
                        className={`pill ${
                          s.status === 'ok'
                            ? 'success'
                            : s.status === 'awaiting_confirmation'
                            ? 'warn'
                            : s.status === 'not_configured'
                            ? 'accent'
                            : 'danger'
                        }`}
                      >
                        {s.status === 'ok' ? <CheckCircle2 size={11} /> : <AlertTriangle size={11} />}
                        {s.tool}: {s.status}
                      </span>
                    ))}
                  </div>
                )}
                {msg.role === 'assistant' && msg.metadata?.provider && (
                  <div className="msg-meta">
                    <span>{msg.metadata.provider}</span>
                    {msg.metadata.model && <span>· {msg.metadata.model}</span>}
                  </div>
                )}
              </div>
            );
          })}

          {pendingConfirmations.length > 0 && (
            <div className="stack">
              {pendingConfirmations.map((c) => (
                <ConfirmCard key={c.id} confirmation={c} onDecide={handleDecide} />
              ))}
            </div>
          )}

          {sending && <div className="msg assistant muted">Thinking &amp; planning tools...</div>}
          {error && (
            <div className="card" style={{ borderColor: 'rgba(248,113,113,0.4)', color: 'var(--danger)' }}>
              {error}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {listening && (
          <div className="quick-prompts" style={{ paddingBottom: 6 }}>
            <span className="pill danger">
              <Mic size={12} /> {voiceStatus || 'Listening…'}
            </span>
            {voiceInterim && <span className="muted">“{voiceInterim}”</span>}
          </div>
        )}

        {messages.length > 0 && !listening && (
          <div className="quick-prompts">
            {QUICK_PROMPTS.slice(0, 4).map((q) => (
              <button key={q} className="btn btn-sm" onClick={() => sendMessage(q)}>
                {q}
              </button>
            ))}
          </div>
        )}

        <form
          className="chat-composer"
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage();
          }}
        >
          <button
            type="button"
            className={`btn mic-btn ${listening ? 'listening' : ''}`}
            onClick={toggleVoice}
            title="Voice input (Web Speech API)"
          >
            {listening ? <MicOff size={16} /> : <Mic size={16} />}
          </button>
          <button
            type="button"
            className={`btn ${ttsEnabled ? 'btn-primary' : ''}`}
            onClick={() => setTtsEnabled((v) => !v)}
            title="Toggle spoken replies (TTS)"
          >
            {ttsEnabled ? <Volume2 size={16} /> : <VolumeX size={16} />}
          </button>
          <input
            className="input"
            placeholder="Ask JARVIS to prepare your day, open apps, check emails, or find files..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={sending}
          />
          <button type="submit" className="btn btn-primary" disabled={sending || !input.trim()}>
            <Send size={15} /> Send
          </button>
        </form>
      </section>

      <aside className="chat-history">
        <button className="btn btn-sm" onClick={startNewChat}>
          <Plus size={14} /> New Session
        </button>
        <div className="dim" style={{ marginTop: 8, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          History
        </div>
        {conversations.map((c) => (
          <div
            key={c.id}
            className={`history-item ${activeId === c.id ? 'active' : ''}`}
            onClick={() => selectConversation(c.id)}
          >
            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {c.title}
            </span>
            <Trash2
              size={13}
              style={{ flexShrink: 0, opacity: 0.65 }}
              onClick={(e) => removeConversation(e, c.id)}
            />
          </div>
        ))}
        {conversations.length === 0 && <div className="dim">No conversations yet.</div>}
      </aside>
    </div>
  );
}
