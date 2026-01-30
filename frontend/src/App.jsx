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

// --- Custom Safe Markdown Formatter (Prevents library-specific crashes) ---
const SafeMarkdown = ({ children, className }) => {
  if (!children || typeof children !== 'string') return null;

  // Split by double newlines for paragraphs
  const paragraphs = children.split('\n\n');

  return (
    <div className={className}>
      {paragraphs.map((p, i) => {
        // Simple Header Check
        if (p.startsWith('## ')) {
          return <h3 key={i} style={{ fontWeight: 800, margin: '1.5em 0 0.5em', color: '#1a1a1a' }}>{p.replace('## ', '')}</h3>;
        }
        if (p.startsWith('# ')) {
          return <h2 key={i} style={{ fontWeight: 800, margin: '1.5em 0 0.5em', color: '#1a1a1a' }}>{p.replace('# ', '')}</h2>;
        }

        // Bold Formatting
        const parts = p.split(/(\*\*.*?\*\*)/g);
        return (
          <p key={i} style={{ margin: '1em 0', lineHeight: '1.7' }}>
            {parts.map((part, pi) => {
              if (part.startsWith('**') && part.endsWith('**')) {
                return <strong key={pi} style={{ color: '#4285f4', fontWeight: 700 }}>{part.slice(2, -2)}</strong>;
              }
              return part;
            })}
          </p>
        );
      })}
    </div>
  );
};

// --- Animated Gemini-Style Logo ---
const MaddyLogo = () => (
  <div className="maddy-logo-container">
    <motion.div
      className="maddy-logo"
      animate={{
        scale: [1, 1.05, 1],
        rotate: [0, 2, -2, 0],
        filter: [
          "drop-shadow(0 0 8px rgba(99, 102, 241, 0.3))",
          "drop-shadow(0 0 15px rgba(168, 85, 247, 0.5))",
          "drop-shadow(0 0 8px rgba(99, 102, 241, 0.3))"
        ]
      }}
      transition={{
        duration: 4,
        repeat: Infinity,
        ease: "easeInOut"
      }}
    >
      <img
        src="/maddy_sidebar_icon.png"
        alt="Maddy AI"
        style={{ width: '100%', height: '100%', objectFit: 'contain' }}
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
    }, 40); // Fast but visible word-by-word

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

      <style>{`
        /* --- MADDY PREMIUM THEME --- */
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

        .app-container.maddy-theme {
          display: flex;
          height: 100vh;
          width: 100vw;
          background: #ffffff;
          font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
          color: #1a1a1a;
          overflow: hidden;
        }

        /* --- LOGO ANIMATION --- */
        .maddy-logo-container { padding: 5px; }
        .maddy-logo {
          width: 32px;
          height: 32px;
          position: relative;
          display: flex;
          align-items: center;
          justify-content: center;
        }
        .maddy-title { font-size: 20px; font-weight: 800; background: linear-gradient(90deg, #4285f4, #9b72cb); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }

        /* --- SIDEBAR COMMON --- */
        .sidebar {
          width: 280px;
          background: #fcfcfc;
          border-right: 1px solid #f0f0f0;
          display: flex;
          flex-direction: column;
          transition: all 0.4s cubic-bezier(0.19, 1, 0.22, 1);
          position: relative;
          z-index: 50;
        }
        .sidebar.closed { width: 0; border: none; overflow: hidden; }
        .doc-sidebar { border-right: none; border-left: 1px solid #f0f0f0; }

        .sidebar-header {
          height: 80px;
          padding: 0 20px;
          display: flex;
          align-items: center;
          gap: 12px;
        }
        .logo-text { flex-grow: 1; }
        .logo-text span { font-size: 10px; color: #a1a1a1; text-transform: uppercase; font-weight: 700; letter-spacing: 0.5px; }

        .collapse-btn { width: 32px; height: 32px; border-radius: 8px; border: none; background: #f0f0f0; color: #666; display: flex; align-items: center; justify-content: center; cursor: pointer; }
        .collapse-btn:hover { background: #e5e5e5; }

        .sidebar-action { padding: 0 20px 20px; }
        .new-chat-btn, .upload-btn {
          width: 100%;
          height: 48px;
          border-radius: 14px;
          border: 1px solid #e0e0e0;
          background: white;
          color: #1a1a1a;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 10px;
          font-weight: 600;
          font-size: 14px;
          cursor: pointer;
          transition: all 0.2s;
          box-shadow: 0 2px 5px rgba(0,0,0,0.02);
        }
        .new-chat-btn:hover, .upload-btn:hover { border-color: #9b72cb; color: #9b72cb; transform: translateY(-1px); box-shadow: 0 4px 10px rgba(155, 114, 203, 0.1); }

        .nav-section { padding: 10px 10px; display: flex; flex-direction: column; overflow: hidden; }
        .nav-section.grow { flex-grow: 1; }
        .section-title { font-size: 11px; font-weight: 800; color: #b1b1b1; text-transform: uppercase; padding: 0 15px 10px; }

        /* --- THREADS (LEFT) --- */
        .threads-container { overflow-y: auto; flex-grow: 1; padding: 0 10px; }
        .thread-item {
          display: flex;
          align-items: center;
          gap: 12px;
          padding: 12px 14px;
          border-radius: 12px;
          cursor: pointer;
          transition: all 0.2s;
          color: #555;
          margin-bottom: 2px;
        }
        .thread-item:hover { background: #f5f5f5; color: #1a1a1a; }
        .thread-item.active { background: #eef2ff; color: #4338ca; }
        .thread-icon { opacity: 0.5; }
        .thread-label { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 0.85rem; }
        
        .rename-input {
          background: transparent;
          border: 1px solid #6366f1;
          color: white;
          border-radius: 4px;
          padding: 2px 4px;
          font-size: 0.85rem;
          width: 100%;
          outline: none;
        }

        .thread-actions {
          display: flex;
          gap: 4px;
          opacity: 0;
          transition: opacity 0.2s;
        }
        .thread-item:hover .thread-actions, .thread-item.active .thread-actions {
          opacity: 1;
        }
        .action-btn {
          padding: 4px;
          border-radius: 4px;
          color: #94a3b8;
          background: transparent;
          transition: all 0.2s;
        }
        .action-btn:hover { background: #e2e8f0; }
        .action-btn.rename:hover { color: #4338ca; }
        .action-btn.delete:hover { color: #ef4444; background: #fee2e2; }
        .action-btn.delete.confirm-danger {
          background: #450a0a;
          color: #fca5a5;
          width: auto;
          padding: 2px 6px;
        }

        .sidebar-action { padding: 1.5rem 1rem; }

        /* --- DOCUMENTS (RIGHT) --- */
        .docs-list { overflow-y: auto; flex-grow: 1; padding: 0 10px; }
        .doc-card {
          display: flex;
          align-items: center;
          gap: 12px;
          padding: 10px;
          background: white;
          border: 1px solid #f0f0f0;
          border-radius: 12px;
          margin-bottom: 8px;
          transition: all 0.2s;
        }
        .doc-card:hover { border-color: #d0d0d0; box-shadow: 0 2px 8px rgba(0,0,0,0.03); }
        .doc-type-icon { width: 32px; height: 32px; background: #f8f8f8; border-radius: 8px; display: flex; align-items: center; justify-content: center; color: #888; }
        .doc-detail { overflow: hidden; }
        .doc-name { font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .doc-meta { font-size: 10px; color: #a1a1a1; }

        /* --- CHAT MAIN --- */
        .chat-main {
          flex-grow: 1;
          display: flex;
          flex-direction: column;
          background: white;
          max-width: 1000px;
          margin: 0 auto;
          width: 100%;
          border-radius: 20px;
        }

        .chat-top-bar {
          height: 80px;
          padding: 0 40px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          border-bottom: 1px solid #f8f8f8;
        }
        .status-badge { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 700; color: #666; background: #f9f9f9; padding: 6px 12px; border-radius: 20px; }
        .pulse { width: 8px; height: 8px; background: #2ecc71; border-radius: 50%; animation: pulse-anim 2s infinite; }
        @keyframes pulse-anim { 0% { opacity: 1; } 50% { opacity: 0.4; } 100% { opacity: 1; } }

        .center-branding { display: flex; align-items: center; gap: 8px; font-size: 11px; color: #c0c0c0; text-transform: uppercase; font-weight: 800; letter-spacing: 0.5px; }

        .messages-viewport { flex-grow: 1; overflow-y: auto; padding: 40px 0; }
        .message-list-container { max-width: 800px; margin: 0 auto; width: 100%; padding: 0 24px; }

        .msg-row { margin-bottom: 40px; display: flex; flex-direction: column; }
        .msg-row.user { align-items: flex-end; }
        
        .msg-box { max-width: 90%; width: 100%; }
        .user .msg-content { 
          background: #f4f4f4; 
          padding: 16px 24px; 
          border-radius: 24px; 
          border-bottom-right-radius: 4px;
          font-size: 15px;
          color: #1a1a1a;
          display: inline-block;
          float: right;
        }
        
        .assistant .msg-content { font-size: 16px; line-height: 1.7; color: #1a1a1a; }
        .markdown-content h1, .markdown-content h2, .markdown-content h3 { margin: 1.5em 0 0.5em; font-weight: 800; }
        .markdown-content p { margin: 1em 0; }
        .markdown-content strong { color: #4285f4; font-weight: 700; }

        .msg-sources { margin-top: 24px; padding-top: 24px; border-top: 1px solid #f0f0f0; }
        .sources-header { font-size: 11px; font-weight: 800; color: #a1a1a1; text-transform: uppercase; margin-bottom: 12px; }
        .sources-grid { display: flex; flex-wrap: wrap; gap: 8px; }
        .source-card { 
          display: flex; 
          align-items: center; 
          gap: 8px; 
          padding: 6px 12px; 
          background: #fdfdfd; 
          border: 1px solid #eeeeee; 
          border-radius: 8px; 
          font-size: 11px; 
          font-weight: 700; 
          color: #666;
        }

        .thinking-bubble { display: flex; gap: 5px; padding: 10px 0; }
        .thinking-bubble span { width: 6px; height: 6px; background: #ddd; border-radius: 50%; animation: bounce 1.4s infinite ease-in-out both; }
        .thinking-bubble span:nth-child(1) { animation-delay: -0.32s; }
        .thinking-bubble span:nth-child(2) { animation-delay: -0.16s; }
        @keyframes bounce { 0%, 80%, 100% { transform: scale(0); } 40% { transform: scale(1.0); } }

        /* --- INPUT --- */
        .input-panel { padding: 20px 40px 40px; background: white; }
        .input-box-wrapper { 
          max-width: 800px; 
          margin: 0 auto; 
          background: #f7f7f7; 
          border-radius: 24px; 
          padding: 10px 10px 10px 24px; 
          display: flex; 
          align-items: center;
          transition: all 0.2s;
          border: 1px solid transparent;
        }
        .input-box-wrapper:focus-within { background: white; border-color: #9b72cb; box-shadow: 0 10px 30px rgba(155, 114, 203, 0.1); }
        
        .input-box-wrapper textarea {
          flex-grow: 1;
          background: transparent;
          border: none;
          outline: none;
          font-family: inherit;
          font-size: 15px;
          height: 24px;
          resize: none;
          padding: 4px 0;
        }

        .send-btn { 
          width: 40px; 
          height: 40px; 
          background: #1a1a1a; 
          color: white; 
          border: none; 
          border-radius: 12px; 
          display: flex; 
          align-items: center; 
          justify-content: center; 
          cursor: pointer;
          transition: all 0.2s;
        }
        .send-btn:hover:not(:disabled) { transform: scale(1.05); background: #9b72cb; }
        .send-btn:disabled { opacity: 0.3; cursor: not-allowed; }

        .input-hint { text-align: center; font-size: 11px; color: #b1b1b1; margin-top: 12px; }

        /* --- EXTRAS --- */
        .expand-trigger {
          position: absolute;
          top: 80px;
          width: 32px;
          height: 32px;
          background: #f7f7f7;
          border: 1px solid #f0f0f0;
          border-radius: 50%;
          display: flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          z-index: 1000;
          box-shadow: 0 2px 8px rgba(0,0,0,0.05);
        }
        .expand-trigger.left { left: 10px; }
        .expand-trigger.right { right: 10px; }

        .scroll-nice::-webkit-scrollbar { width: 4px; }
        .scroll-nice::-webkit-scrollbar-thumb { background: #e8e8e8; border-radius: 10px; }
        .scroll-nice::-webkit-scrollbar-thumb:hover { background: #d0d0d0; }

        .animate-spin { animation: spin 1s linear infinite; }
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
      `}</style>
    </div>
  );
}
