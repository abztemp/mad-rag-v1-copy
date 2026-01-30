import React, { useState, useEffect, useRef } from 'react';
import {
  Plus,
  Files,
  MessageSquare,
  Send,
  FileText,
  Trash2,
  Loader2,
  UploadCloud,
  ChevronLeft,
  ChevronRight,
  Edit3,
  Sparkles,
  Zap,
  LayoutGrid,
  Search,
  BookOpen
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

// --- Custom Safe Markdown Formatter ---
const SafeMarkdown = ({ children, className }) => {
  if (!children || typeof children !== 'string') return null;
  const paragraphs = children.split('\n\n');
  return (
    <div className={className}>
      {paragraphs.map((p, i) => {
        if (p.startsWith('### ')) return <h4 key={i} className="md-h4">{p.replace('### ', '')}</h4>;
        if (p.startsWith('## ')) return <h3 key={i} className="md-h3">{p.replace('## ', '')}</h3>;

        if (p.includes('\n* ') || p.startsWith('* ')) {
          const items = p.trim().split('\n* ').map(item => item.replace('* ', '').trim()).filter(Boolean);
          return (
            <ul key={i} className="md-ul">
              {items.map((item, ii) => <li key={ii}>{renderBold(item)}</li>)}
            </ul>
          );
        }
        return <p key={i} className="md-p">{renderBold(p)}</p>;
      })}
    </div>
  );
};

const renderBold = (text) => {
  const parts = text.split(/(\*\*.*?\*\*)/g);
  return parts.map((part, pi) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={pi}>{part.slice(2, -2)}</strong>;
    }
    return part;
  });
};

// --- Magical Sphere Empty State ---
const MagicalSphere = ({ onPromptClick }) => {
  const ideas = [
    { text: "Summarize my recent research papers", icon: <Zap size={14} /> },
    { text: "What are the key findings about Attention?", icon: <Search size={14} /> },
    { text: "Compare the usage of ChatGPT in research", icon: <LayoutGrid size={14} /> },
    { text: "Draft an executive summary of uploaded files", icon: <BookOpen size={14} /> }
  ];

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.9 }}
      animate={{ opacity: 1, scale: 1 }}
      className="empty-state-container"
    >
      <div className="magical-sphere-wrapper">
        <div className="sphere-glow"></div>
        <div className="sphere-core"></div>
      </div>

      <motion.h2
        initial={{ y: 20, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        transition={{ delay: 0.3 }}
        style={{ fontWeight: 800, fontSize: '2rem', marginBottom: '8px' }}
      >
        How can I help you today?
      </motion.h2>
      <p style={{ color: '#9ca3af', marginBottom: '32px' }}>Start a conversation to unlock your knowledge base.</p>

      <div className="idea-grid">
        {ideas.map((idea, idx) => (
          <motion.div
            key={idx}
            className="idea-card"
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            onClick={() => onPromptClick(idea.text)}
          >
            <div style={{ color: '#00f2ff', marginBottom: '8px' }}>{idea.icon}</div>
            <div style={{ fontSize: '0.9rem', fontWeight: 500 }}>{idea.text}</div>
          </motion.div>
        ))}
      </div>
    </motion.div>
  );
};

// --- Typewriter Component ---
const Typewriter = ({ text }) => {
  const [displayedText, setDisplayedText] = useState("");
  const words = text.split(" ");
  const indexRef = useRef(0);

  useEffect(() => {
    setDisplayedText("");
    indexRef.current = 0;
    if (!text) return;
    const interval = setInterval(() => {
      if (indexRef.current < words.length) {
        setDisplayedText((prev) => prev + (prev ? " " : "") + words[indexRef.current]);
        indexRef.current++;
      } else {
        clearInterval(interval);
      }
    }, 25);
    return () => clearInterval(interval);
  }, [text]);

  return <SafeMarkdown className="markdown-content">{displayedText || ""}</SafeMarkdown>;
};

export default function App() {
  const [sessions, setSessions] = useState([]);
  const [currentSessionId, setCurrentSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [inputValue, setInputValue] = useState('');
  const [uploadProgress, setUploadProgress] = useState(0);
  const [isThinking, setIsThinking] = useState(false);
  const [isLeftSidebarOpen, setIsLeftSidebarOpen] = useState(true);
  const [isRightSidebarOpen, setIsRightSidebarOpen] = useState(true);
  const [streamingText, setStreamingText] = useState("");
  const [deletingSessionId, setDeletingSessionId] = useState(null);

  const messagesEndRef = useRef(null);
  const scrollToBottom = () => messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });

  useEffect(() => { scrollToBottom(); }, [messages, streamingText, isThinking]);

  // --- API Integrations ---
  const fetchSessions = async () => {
    const res = await fetch('/api/v1/chat/sessions');
    const data = await res.json();
    setSessions(data);
  };

  const fetchDocuments = async () => {
    const res = await fetch('/api/v1/upload/documents');
    const data = await res.json();
    setDocuments(data.documents || []);
  };

  const createNewChat = async () => {
    const res = await fetch('/api/v1/chat/session', { method: 'POST' });
    const data = await res.json();
    setCurrentSessionId(data.session_id);
    setMessages([]);
    setStreamingText("");
    fetchSessions();
  };

  const deleteSession = async (sessionId) => {
    await fetch(`/api/v1/chat/session/${sessionId}`, { method: 'DELETE' });
    const remaining = sessions.filter(s => s.session_id !== sessionId);
    setSessions(remaining);
    if (currentSessionId === sessionId) {
      if (remaining.length > 0) switchSession(remaining[0].session_id);
      else { setCurrentSessionId(null); setMessages([]); }
    }
  };

  const switchSession = async (sessionId) => {
    if (sessionId === currentSessionId) return;
    setCurrentSessionId(sessionId);
    const res = await fetch(`/api/v1/chat/history/${sessionId}`);
    const data = await res.json();
    setMessages(data.messages || []);
    setStreamingText("");
  };

  const deleteDocument = async (docId) => {
    await fetch(`/api/v1/upload/documents/${docId}`, { method: 'DELETE' });
    fetchDocuments();
  };

  const handleSendMessage = async (customText = null) => {
    const text = customText || inputValue;
    if (!text.trim() || isThinking) return;

    if (!currentSessionId) {
      const res = await fetch('/api/v1/chat/session', { method: 'POST' });
      const data = await res.json();
      setCurrentSessionId(data.session_id);
    }

    setMessages(prev => [...prev, { role: 'user', content: text }]);
    setInputValue('');
    setIsThinking(true);
    setStreamingText("");

    const response = await fetch('/api/v1/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, session_id: currentSessionId || undefined })
    });

    const data = await response.json();
    if (response.ok) {
      setStreamingText(data.answer);
      setTimeout(() => {
        setMessages(prev => [...prev, { role: 'assistant', content: data.answer, sources: data.sources }]);
        setStreamingText("");
        setIsThinking(false);
        fetchSessions();
      }, (data.answer.split(" ").length * 30) + 1000);
    } else {
      setMessages(prev => [...prev, { role: 'assistant', content: "Error communication with MADdy." }]);
      setIsThinking(false);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    setUploadProgress(10);
    const formData = new FormData();
    formData.append('file', file);
    setUploadProgress(40);
    try {
      await fetch('/api/v1/upload', { method: 'POST', body: formData });
      setUploadProgress(100);
      setTimeout(() => { setUploadProgress(0); fetchDocuments(); }, 1000);
    } catch { setUploadProgress(0); }
  };

  useEffect(() => {
    fetchSessions();
    fetchDocuments();
  }, []);

  return (
    <div className="app-container aura-theme">

      {/* --- LEFT SIDEBAR: History --- */}
      <aside className={`aura-panel sidebar history-sidebar ${!isLeftSidebarOpen ? 'redacted' : ''}`}>
        <div className="sidebar-header">
          <div className="logo-section" style={{ cursor: 'pointer' }} onClick={() => setIsLeftSidebarOpen(!isLeftSidebarOpen)}>
            <Sparkles style={{ color: '#00f2ff' }} />
            <span style={{ fontWeight: 800, fontSize: '1.2rem' }}>Maddy</span>
          </div>
          <button className="redacted-toggle" onClick={() => setIsLeftSidebarOpen(!isLeftSidebarOpen)}>
            {isLeftSidebarOpen ? <ChevronLeft size={16} /> : <ChevronRight size={16} />}
          </button>
        </div>

        <div className="sidebar-action">
          <button className="aura-btn primary-btn" onClick={createNewChat} style={{ width: '100%', justifyContent: isLeftSidebarOpen ? 'center' : 'center' }}>
            <Plus size={18} />
            {isLeftSidebarOpen && <span>New Thread</span>}
          </button>
        </div>

        <div className="nav-section scroll-nice">
          {isLeftSidebarOpen && <div className="section-title">Recent Chats</div>}
          {sessions.map(s => (
            <div
              key={s.session_id}
              className={`thread-item ${currentSessionId === s.session_id ? 'active' : ''}`}
              onClick={() => switchSession(s.session_id)}
            >
              <MessageSquare size={16} className="thread-icon" />
              {isLeftSidebarOpen && <span className="thread-label">{s.last_message || "New Conversation"}</span>}
              {isLeftSidebarOpen && currentSessionId === s.session_id && (
                <Trash2 size={12} style={{ opacity: 0.5 }} onClick={(e) => { e.stopPropagation(); deleteSession(s.session_id); }} />
              )}
            </div>
          ))}
          {sessions.length > 0 && isLeftSidebarOpen && (
            <div style={{ marginTop: 'auto', padding: '20px 0' }}>
              <button className="aura-btn" style={{ width: '100%', fontSize: '12px' }} onClick={() => sessions.forEach(s => deleteSession(s.session_id))}>
                <Trash2 size={14} color="#ef4444" />
                <span>Clear All History</span>
              </button>
            </div>
          )}
        </div>
      </aside>

      {/* --- CENTER PANEL --- */}
      <main className="chat-main">
        {messages.length === 0 && !streamingText ? (
          <MagicalSphere onPromptClick={handleSendMessage} />
        ) : (
          <div className="aura-panel chat-viewport scroll-nice" style={{ flex: 1, marginBottom: '16px' }}>
            <div className="message-list">
              {messages.map((msg, i) => (
                <div key={i} className={`msg-row ${msg.role}`}>
                  <div className="msg-bubble">
                    <SafeMarkdown className="markdown-content">{String(msg.content)}</SafeMarkdown>
                    {msg.sources && msg.sources.length > 0 && (
                      <div className="msg-sources" style={{ marginTop: '12px', borderTop: '1px solid rgba(255,255,255,0.05)', paddingTop: '8px' }}>
                        <div style={{ fontSize: '10px', color: '#6b7280', marginBottom: '4px' }}>SOURCES</div>
                        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                          {msg.sources.map((s, idx) => (
                            <div key={idx} style={{ background: 'rgba(255,255,255,0.05)', padding: '2px 8px', borderRadius: '4px', fontSize: '11px' }}>{s.filename}</div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {streamingText && (
                <div className="msg-row assistant">
                  <div className="msg-bubble">
                    <Typewriter text={streamingText} />
                  </div>
                </div>
              )}
              {isThinking && !streamingText && (
                <div className="msg-row assistant">
                  <div className="msg-bubble" style={{ display: 'flex', gap: '4px' }}>
                    <motion.div animate={{ scale: [1, 1.2, 1] }} transition={{ repeat: Infinity, duration: 1 }} style={{ width: 6, height: 6, borderRadius: '50%', background: '#00f2ff' }} />
                    <motion.div animate={{ scale: [1, 1.2, 1] }} transition={{ repeat: Infinity, duration: 1, delay: 0.2 }} style={{ width: 6, height: 6, borderRadius: '50%', background: '#00f2ff' }} />
                    <motion.div animate={{ scale: [1, 1.2, 1] }} transition={{ repeat: Infinity, duration: 1, delay: 0.4 }} style={{ width: 6, height: 6, borderRadius: '50%', background: '#00f2ff' }} />
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>
          </div>
        )}

        {/* Input Bar */}
        <div className="input-pill">
          <Sparkles size={18} style={{ color: '#00f2ff' }} />
          <textarea
            placeholder="Ask Maddy anything about your files..."
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && (e.preventDefault(), handleSendMessage())}
          />
          <button className="send-btn aura-btn primary-btn" style={{ borderRadius: '50%', width: '40px', height: '40px', padding: 0 }} onClick={() => handleSendMessage()}>
            {isThinking ? <Loader2 className="animate-spin" size={18} /> : <Send size={18} />}
          </button>
        </div>
      </main>

      {/* --- RIGHT SIDEBAR: Documents --- */}
      <aside className={`aura-panel sidebar doc-sidebar ${!isRightSidebarOpen ? 'redacted' : ''}`}>
        <div className="sidebar-header">
          <button className="redacted-toggle" onClick={() => setIsRightSidebarOpen(!isRightSidebarOpen)}>
            {isRightSidebarOpen ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </button>
          <div className="logo-section">
            <Files style={{ color: '#a259ff' }} />
            <span style={{ fontWeight: 800 }}>Database</span>
          </div>
        </div>

        <div className="sidebar-action">
          <label className="aura-btn" style={{ width: '100%', justifyContent: 'center' }}>
            <UploadCloud size={18} />
            {isRightSidebarOpen && <span>Upload</span>}
            <input type="file" onChange={handleFileUpload} hidden />
          </label>

          {uploadProgress > 0 && (
            <div className="upload-progress-container">
              <div className="progress-track">
                <div className="progress-bar" style={{ width: `${uploadProgress}%` }}></div>
              </div>
            </div>
          )}
        </div>

        <div className="nav-section scroll-nice">
          {isRightSidebarOpen && <div className="section-title">Your Assets</div>}
          {documents.map(doc => (
            <div key={doc.id} className="thread-item" style={{ height: 'auto', flexDirection: 'column', alignItems: 'flex-start', gap: '4px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', width: '100%' }}>
                <FileText size={16} style={{ color: '#a259ff' }} />
                {isRightSidebarOpen && <span style={{ flex: 1, fontSize: '0.8rem', overflow: 'hidden', textOverflow: 'ellipsis' }}>{doc.filename}</span>}
                {isRightSidebarOpen && <Trash2 size={12} style={{ opacity: 0.5, cursor: 'pointer' }} onClick={() => deleteDocument(doc.id)} />}
              </div>
              {isRightSidebarOpen && <div style={{ fontSize: '10px', color: '#6b7280', marginLeft: '26px' }}>{doc.metadata?.format || 'PDF'}</div>}
            </div>
          ))}
        </div>
      </aside>

    </div>
  );
}
