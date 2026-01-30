import React, { useState, useEffect, useRef } from 'react';
import {
  Plus,
  Files,
  MessageSquare,
  Send,
  FileText,
  Trash2,
  Loader2,
  Info,
  Menu,
  X,
  PlusCircle,
  UploadCloud,
  ChevronLeft,
  ChevronRight,
  Edit3,
  Sparkles
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

// --- Custom Safe Markdown Formatter ---
const SafeMarkdown = ({ children, className }) => {
  if (!children || typeof children !== 'string') return null;

  const paragraphs = children.split('\n\n');

  return (
    <div className={className}>
      {paragraphs.map((p, i) => {
        // Headers
        if (p.startsWith('### ')) {
          return <h4 key={i} className="md-h4">{p.replace('### ', '')}</h4>;
        }
        if (p.startsWith('## ')) {
          return <h3 key={i} className="md-h3">{p.replace('## ', '')}</h3>;
        }

        // Lists
        if (p.includes('\n* ') || p.startsWith('* ')) {
          const items = p.trim().split('\n* ').map(item => item.replace('* ', '').trim()).filter(Boolean);
          return (
            <ul key={i} className="md-ul">
              {items.map((item, ii) => <li key={ii}>{renderBold(item)}</li>)}
            </ul>
          );
        }

        // Standard Paragraph with Bold support
        return (
          <p key={i} className="md-p">
            {renderBold(p)}
          </p>
        );
      })}
    </div>
  );
};

// Helper for bold rendering
const renderBold = (text) => {
  const parts = text.split(/(\*\*.*?\*\*)/g);
  return parts.map((part, pi) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={pi}>{part.slice(2, -2)}</strong>;
    }
    return part;
  });
};

// --- Animated Gemini-Style Logo ---
const MaddyLogo = () => (
  <div className="maddy-logo-container">
    <motion.div
      className="maddy-logo"
      animate={{
        scale: [1, 1.08, 1],
        rotate: [0, 5, -5, 0],
      }}
      transition={{
        duration: 3,
        repeat: Infinity,
        ease: "easeInOut"
      }}
    >
      <img
        src="/maddy_sidebar_icon.png"
        alt="Maddy AI"
        className="maddy-logo-img"
      />
    </motion.div>
  </div>
);

// --- Typewriter Component for Smooth Streaming ---
const Typewriter = ({ text, onComplete }) => {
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
        if (onComplete) onComplete();
      }
    }, 30); // Faster, snapier streaming

    return () => clearInterval(interval);
  }, [text]);

  return <SafeMarkdown className="markdown-content">{displayedText || ""}</SafeMarkdown>;
};

export default function App() {
  // State for Chat Threads
  const [sessions, setSessions] = useState([]);
  const [currentSessionId, setCurrentSessionId] = useState(null);
  const [messages, setMessages] = useState([
    { role: 'assistant', content: 'Hi, I am **Maddy**! Your advanced RAG assistant. How can I help you explore your knowledge base today?' }
  ]);

  // State for UI
  const [documents, setDocuments] = useState([]);
  const [inputValue, setInputValue] = useState('');
  const [isUploading, setIsUploading] = useState(false);
  const [isThinking, setIsThinking] = useState(false);
  const [isLeftSidebarOpen, setIsLeftSidebarOpen] = useState(true);
  const [isRightSidebarOpen, setIsRightSidebarOpen] = useState(true);
  const [streamingText, setStreamingText] = useState("");

  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, streamingText, isThinking]);

  // --- Core API Functions ---

  const fetchSessions = async () => {
    try {
      const response = await fetch('/api/v1/chat/sessions');
      const data = await response.json();
      setSessions(data);
    } catch (err) {
      console.error('Fetch sessions error:', err);
    }
  };

  const createNewChat = async () => {
    try {
      const response = await fetch('/api/v1/chat/session', { method: 'POST' });
      const data = await response.json();
      setCurrentSessionId(data.session_id);
      setMessages([{ role: 'assistant', content: 'Hi, I am **Maddy**! A new session has been created. Ask me anything about your documents.' }]);
      setInputValue('');
      setStreamingText('');
      setIsThinking(false);
      fetchSessions();
    } catch (err) {
      console.error('Create session error:', err);
    }
  };

  const switchSession = async (sessionId) => {
    if (sessionId === currentSessionId) return;
    setCurrentSessionId(sessionId);
    setStreamingText('');
    setIsThinking(false);
    try {
      const response = await fetch(`/api/v1/chat/history/${sessionId}`);
      const data = await response.json();
      if (data && data.messages) {
        setMessages(data.messages.length > 0 ? data.messages : [{ role: 'assistant', content: 'Welcome back to this conversation!' }]);
      } else {
        setMessages([{ role: 'assistant', content: 'History not available for this session.' }]);
      }
    } catch (err) {
      console.error('Switch session error:', err);
    }
  };

  // Inline Renaming State
  const [editingSessionId, setEditingSessionId] = useState(null);
  const [editName, setEditName] = useState("");

  const startRenaming = (e, session) => {
    e.stopPropagation();
    e.preventDefault();
    setEditingSessionId(session.session_id);
    setEditName(session.last_message || "New Conversation");
  };

  const saveRename = async (sessionId) => {
    if (!editName.trim()) {
      setEditingSessionId(null);
      return;
    }

    try {
      const response = await fetch(`/api/v1/chat/session/${sessionId}?title=${encodeURIComponent(editName)}`, {
        method: 'PATCH'
      });
      if (response.ok) {
        setSessions(prev => prev.map(s => s.session_id === sessionId ? { ...s, last_message: editName } : s));
      }
    } catch (err) {
      console.error('Rename error:', err);
    }
    setEditingSessionId(null);
  };

  // Inline Deletion State
  const [deletingSessionId, setDeletingSessionId] = useState(null);

  const confirmDelete = (e, sessionId) => {
    e.stopPropagation();
    e.preventDefault();
    if (deletingSessionId === sessionId) {
      // Second click - actually delete
      deleteSession(sessionId);
    } else {
      // First click - show confirmation state
      setDeletingSessionId(sessionId);
      // Reset after 3 seconds if not confirmed
      setTimeout(() => setDeletingSessionId(null), 3000);
    }
  };

  const deleteSession = async (sessionId) => {
    try {
      const response = await fetch(`/api/v1/chat/session/${sessionId}`, {
        method: 'DELETE'
      });
      if (response.ok) {
        const remaining = sessions.filter(s => s.session_id !== sessionId);
        setSessions(remaining);

        // If we deleted the active session, switch to another one or create new
        if (currentSessionId === sessionId) {
          if (remaining.length > 0) {
            switchSession(remaining[0].session_id);
          } else {
            createNewChat();
          }
        }
      }
    } catch (err) {
      console.error('Delete error:', err);
    }
    setDeletingSessionId(null);
  };

  const handleSendMessage = async () => {
    if (!inputValue.trim() || isThinking) return;

    const userMsg = { role: 'user', content: inputValue };
    setMessages(prev => [...prev, userMsg]);
    setInputValue('');
    setIsThinking(true);
    setStreamingText("");

    try {
      const response = await fetch('/api/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: inputValue,
          include_history: true,
          session_id: currentSessionId
        })
      });

      const data = await response.json();
      if (response.ok) {
        // Sync session ID if it was null
        if (!currentSessionId && data.session_id) {
          setCurrentSessionId(data.session_id);
        }

        // Start streaming effect on frontend
        setStreamingText(data.answer);
        const finalSources = data.sources;
        const finalizeResponse = () => {
          setMessages(prev => [...prev, { role: 'assistant', content: data.answer, sources: finalSources }]);
          setStreamingText("");
          setIsThinking(false);
          fetchSessions(); // Update history labels
        };
        // The Typewriter component will call back or we wait
        setTimeout(finalizeResponse, (data.answer.split(" ").length * 50) + 500);
      } else {
        throw new Error(data.detail || 'Failed to get answer');
      }
    } catch (err) {
      setMessages(prev => [...prev, { role: 'assistant', content: `❌ Error: ${err.message}` }]);
      setIsThinking(false);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    setIsUploading(true);
    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await fetch('/api/v1/upload', {
        method: 'POST',
        body: formData
      });
      if (response.ok) {
        fetchDocuments();
      }
    } catch (err) {
      console.error('Upload error:', err);
    } finally {
      setIsUploading(false);
    }
  };

  const fetchDocuments = async () => {
    try {
      const response = await fetch('/api/v1/upload/documents');
      const data = await response.json();
      setDocuments(data.documents || []);
    } catch (err) {
      console.error('Fetch docs error:', err);
    }
  };

  useEffect(() => {
    const init = async () => {
      await fetchDocuments();
      const response = await fetch('/api/v1/chat/sessions');
      const data = await response.json();
      setSessions(data);
      if (data.length > 0 && !currentSessionId) {
        switchSession(data[0].session_id);
      }
    };
    init();
    const interval = setInterval(() => {
      fetchSessions();
      fetchDocuments();
    }, 15000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="app-container maddy-theme">

      {/* --- LEFT SIDEBAR: Chat History --- */}
      <aside className={`sidebar history-sidebar ${isLeftSidebarOpen ? 'open' : 'closed'}`}>
        <div className="sidebar-header">
          <MaddyLogo />
          <div className="logo-text">
            <h1 className="maddy-title">Maddy</h1>
            <span>Intelligence Suite</span>
          </div>
          <button className="collapse-btn" onClick={() => setIsLeftSidebarOpen(false)}>
            <ChevronLeft size={18} />
          </button>
        </div>

        <div className="sidebar-action">
          <button className="new-chat-btn" onClick={createNewChat}>
            <Plus size={18} />
            <span>New Thread</span>
          </button>
        </div>

        <div className="nav-section grow">
          <div className="section-title">Recent Conversations</div>
          <div className="threads-container scroll-nice">
            {sessions.map((s) => (
              <div
                key={s.session_id}
                className={`thread-item ${currentSessionId === s.session_id ? 'active' : ''}`}
                onClick={() => switchSession(s.session_id)}
              >
                <MessageSquare size={14} className="thread-icon" />
                <div className="thread-label">
                  {editingSessionId === s.session_id ? (
                    <input
                      autoFocus
                      type="text"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      onBlur={() => saveRename(s.session_id)}
                      onKeyDown={(e) => e.key === 'Enter' && saveRename(s.session_id)}
                      onClick={(e) => e.stopPropagation()}
                      className="rename-input"
                    />
                  ) : (
                    <span className="thread-text">{s.last_message || "New Conversation"}</span>
                  )}
                </div>
                {currentSessionId === s.session_id && editingSessionId !== s.session_id && (
                  <div className="thread-actions">
                    <button
                      className="action-btn rename"
                      onClick={(e) => startRenaming(e, s)}
                      title="Rename"
                    >
                      <Edit3 size={12} />
                    </button>
                    <button
                      className={`action-btn delete ${deletingSessionId === s.session_id ? 'confirm-danger' : ''}`}
                      onClick={(e) => confirmDelete(e, s.session_id)}
                      title={deletingSessionId === s.session_id ? "Confirm Delete?" : "Delete"}
                    >
                      {deletingSessionId === s.session_id ? (
                        <span style={{ fontSize: '10px', fontWeight: 'bold', color: '#fca5a5' }}>Sure?</span>
                      ) : (
                        <Trash2 size={12} />
                      )}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

      </aside>
      {!isLeftSidebarOpen && (
        <button className="expand-trigger left" onClick={() => setIsLeftSidebarOpen(true)}>
          <ChevronRight size={20} />
        </button>
      )}

      {/* --- CENTER PANEL: Interaction --- */}
      <main className="chat-main">
        <div className="chat-top-bar">
          <div className="status-badge">
            <div className="pulse"></div>
            <span>Active: {currentSessionId ? `Thread #${currentSessionId.slice(-4)}` : 'New Consultation'}</span>
          </div>
          <div className="center-branding">
            <img src="/maddy_logo.png" className="w-6 h-6 object-contain" alt="Maddy Logo" style={{ width: 24, height: 24 }} />
            <span>Powered by MAD RAG Engine</span>
          </div>
        </div>

        <div className="messages-viewport scroll-nice">
          <div className="message-list-container">
            <AnimatePresence initial={false}>
              {messages.map((msg, i) => (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  className={`msg-row ${msg.role}`}
                >
                  <div className="msg-box">
                    <div className="msg-content">
                      <SafeMarkdown className="markdown-content">{String(msg.content || "")}</SafeMarkdown>
                    </div>
                    {msg.sources && msg.sources.length > 0 && (
                      <div className="msg-sources">
                        <div className="sources-header">Verified Sources</div>
                        <div className="sources-grid">
                          {msg.sources.map((s, si) => (
                            <div key={si} className="source-card" title={s.preview}>
                              <FileText size={12} />
                              <span>{s.filename}</span>
                              {s.page && <span className="page-num">p.{s.page}</span>}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </motion.div>
              ))}
            </AnimatePresence>

            {streamingText && (
              <div className="msg-row assistant streaming">
                <div className="msg-box">
                  <div className="msg-content">
                    <Typewriter text={streamingText} />
                  </div>
                </div>
              </div>
            )}

            {isThinking && !streamingText && (
              <div className="msg-row assistant thinking">
                <div className="thinking-bubble">
                  <span></span><span></span><span></span>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>
        </div>

        <div className="input-panel">
          <div className="input-box-wrapper">
            <textarea
              placeholder="Message Maddy..."
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && (e.preventDefault(), handleSendMessage())}
            />
            <button
              className="send-btn"
              onClick={handleSendMessage}
              disabled={!inputValue.trim() || isThinking}
            >
              {isThinking ? <Loader2 className="animate-spin" size={18} /> : <Send size={18} />}
            </button>
          </div>
          <p className="input-hint">Maddy can help you analyze documents. Check important facts.</p>
        </div>
      </main>

      {/* --- RIGHT SIDEBAR: Documents --- */}
      <aside className={`sidebar doc-sidebar ${isRightSidebarOpen ? 'open' : 'closed'}`}>
        <div className="sidebar-header">
          <button className="collapse-btn" onClick={() => setIsRightSidebarOpen(false)}>
            <ChevronRight size={18} />
          </button>
          <div className="logo-text align-right">
            <h1>Knowledge</h1>
            <span>Base Assets</span>
          </div>
          <div className="header-icon"><Files size={18} /></div>
        </div>

        <div className="sidebar-action">
          <label className="upload-btn">
            <UploadCloud size={18} />
            <span>Sync Files</span>
            <input type="file" onChange={handleFileUpload} hidden />
          </label>
        </div>

        <div className="nav-section grow">
          <div className="section-title flex justify-between">
            <span>Documents</span>
            <span className="count-pill">{documents.length}</span>
          </div>
          <div className="docs-list scroll-nice">
            {documents.map((doc, i) => (
              <div key={doc.id || i} className="doc-card">
                <div className="doc-type-icon">
                  <FileText size={14} />
                </div>
                <div className="doc-detail">
                  <div className="doc-name">{doc.filename}</div>
                  <div className="doc-meta">{doc.file_type}</div>
                </div>
              </div>
            ))}
            {documents.length === 0 && (
              <div className="empty-state">
                <p>No documents synced.</p>
              </div>
            )}
            {isUploading && (
              <div className="doc-card loading">
                <Loader2 className="animate-spin" size={12} />
                <span>Processing...</span>
              </div>
            )}
          </div>
        </div>

      </aside>
      {!isRightSidebarOpen && (
        <button className="expand-trigger right" onClick={() => setIsRightSidebarOpen(true)}>
          <ChevronLeft size={20} />
        </button>
      )}

    </div>
  );
}
