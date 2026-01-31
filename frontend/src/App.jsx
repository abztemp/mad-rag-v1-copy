import React, { useState, useEffect, useRef } from 'react';
import {
  MessageSquare,
  Trash2,
  Plus,
  ArrowLeft,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  FileText,
  Send,
  Search,
  MoreHorizontal,
  Zap,
  Loader2,
  Edit2,
  UploadCloud,
  ShieldCheck,
  BarChart3,
  LogIn,
  UserPlus,
  LogOut,
  User
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

// --- Safe Markdown ---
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

/* --- Fluid Sphere Component --- */
const FluidSphere = ({ size = 'large' }) => (
  <div className={`fluid-sphere-container ${size}`}>
    <div className="fluid-sphere"></div>
  </div>
);

/* --- Input Component --- */
const NexInput = ({ value, onChange, onSend, isThinking }) => (
  <div className="input-stage-wrapper">
    <div className="input-stage">
      <div className="nex-input-container">
        <textarea
          placeholder="Ask MADdy anything..."
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && (e.preventDefault(), onSend())}
        />
        <div className="nex-input-actions">
          <button className="input-btn send-btn-nexus" onClick={onSend} disabled={isThinking}>
            <ChevronRight size={18} />
          </button>
        </div>
      </div>
    </div>
    <div className="nex-footer">Powered by MAD RAG engine</div>
  </div>
);

export default function App() {
  const [sessions, setSessions] = useState([]);
  const [currentSessionId, setCurrentSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [inputValue, setInputValue] = useState('');
  const [generatingStatus, setGeneratingStatus] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const [isHistSidebarOpen, setIsHistSidebarOpen] = useState(true);
  const [isAssetSidebarOpen, setIsAssetSidebarOpen] = useState(true);
  const [activeNav, setActiveNav] = useState('chat');
  const [searchQuery, setSearchQuery] = useState('');
  const [editingSessionId, setEditingSessionId] = useState(null);
  const [editName, setEditName] = useState('');
  const [uploadProgress, setUploadProgress] = useState(0);
  const [theme, setTheme] = useState('dark'); // 'dark' or 'light'
  const [isThemeTransitioning, setIsThemeTransitioning] = useState(false);
  const [rippleOrigin, setRippleOrigin] = useState({ x: 0, y: 0 });

  // Auth State
  const [isAuthenticated, setIsAuthenticated] = useState(!!localStorage.getItem('token'));
  const [authMode, setAuthMode] = useState('login'); // 'login' or 'register'
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState('');
  const [authMessage, setAuthMessage] = useState('');
  const [isAuthLoading, setIsAuthLoading] = useState(false);

  const messagesEndRef = useRef(null);
  const scrollToBottom = () => messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });

  useEffect(() => { scrollToBottom(); }, [messages, isTyping]);

  // --- API Handlers ---
  const getHeaders = () => ({
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${localStorage.getItem('token')}`
  });

  const handleAuth = async (e) => {
    e.preventDefault();
    setAuthError('');
    setAuthMessage('');
    setIsAuthLoading(true);

    const endpoint = authMode === 'login' ? '/api/v1/auth/login' : '/api/v1/auth/register';

    try {
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password })
      });
      const data = await res.json();

      if (res.ok) {
        if (authMode === 'login') {
          localStorage.setItem('token', data.access_token);
          setIsAuthenticated(true);
        } else {
          setAuthMode('login');
          setAuthMessage('Registration successful! You can now sign in.');
          setPassword('');
        }
      } else {
        setAuthError(data.detail || 'Authentication failed');
      }
    } catch (err) {
      setAuthError('Server communication error');
    } finally {
      setIsAuthLoading(false);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    setIsAuthenticated(false);
    setSessions([]);
    setDocuments([]);
    setMessages([]);
    setCurrentSessionId(null);
  };

  const fetchSessions = async () => {
    if (!isAuthenticated) return;
    const res = await fetch('/api/v1/chat/sessions', { headers: getHeaders() });
    if (res.status === 401) return handleLogout();
    const data = await res.json();
    setSessions(data);
  };

  const fetchDocuments = async () => {
    if (!isAuthenticated) return;
    const res = await fetch('/api/v1/upload/documents', { headers: getHeaders() });
    if (res.status === 401) return handleLogout();
    const data = await res.json();
    setDocuments(data.documents || []);
  };

  const createNewChat = async () => {
    const res = await fetch('/api/v1/chat/session', {
      method: 'POST',
      headers: getHeaders()
    });
    if (res.status === 401) return handleLogout();
    const data = await res.json();
    setCurrentSessionId(data.session_id);
    setMessages([]);
    fetchSessions();
  };

  const switchSession = async (sessionId) => {
    if (sessionId === currentSessionId) return;
    setCurrentSessionId(sessionId);
    const res = await fetch(`/api/v1/chat/history/${sessionId}`, { headers: getHeaders() });
    if (res.status === 401) return handleLogout();
    const data = await res.json();
    setMessages(data.messages || []);
  };

  const deleteSession = async (sessionId) => {
    const res = await fetch(`/api/v1/chat/session/${sessionId}`, {
      method: 'DELETE',
      headers: getHeaders()
    });
    if (res.status === 401) return handleLogout();
    fetchSessions();
    if (currentSessionId === sessionId) {
      setCurrentSessionId(null);
      setMessages([]);
    }
  };

  const renameSession = async (sessionId) => {
    if (!editName.trim()) {
      setEditingSessionId(null);
      return;
    }
    // We'll use the existing /session endpoint if it supports PUT or PATCH,
    // but typically we might need a dedicated endpoint.
    // For now, let's simulate or use the session update if available.
    await fetch(`/api/v1/chat/session/${sessionId}`, {
      method: 'PATCH',
      headers: getHeaders(),
      body: JSON.stringify({ title: editName })
    });
    setEditingSessionId(null);
    setEditName('');
    fetchSessions();
  };

  const handleSendMessage = async (customText = null) => {
    const input = (customText || inputValue).trim();
    if (!input || isTyping) return;

    let activeSessionId = currentSessionId;
    if (!activeSessionId) {
      const res = await fetch('/api/v1/chat/session', {
        method: 'POST',
        headers: getHeaders()
      });
      if (res.status === 401) return handleLogout();
      const data = await res.json();
      activeSessionId = data.session_id;
      setCurrentSessionId(activeSessionId);
    }

    setMessages(prev => [...prev, { role: 'user', content: input }]);
    setInputValue('');
    setIsTyping(true);

    // Simulation of retrieval stages
    setGeneratingStatus('Thinking...');
    await new Promise(r => setTimeout(r, 600));
    setGeneratingStatus('Searching knowledge base...');
    await new Promise(r => setTimeout(r, 800));
    setGeneratingStatus('Synthesizing answer...');

    try {
      const res = await fetch('/api/v1/chat', {
        method: 'POST',
        headers: getHeaders(),
        body: JSON.stringify({
          message: input,
          session_id: activeSessionId,
          namespace: 'default'
        })
      });

      if (!res.ok) {
        throw new Error(`API Error: ${res.status}`);
      }

      const data = await res.json();
      if (!data.answer) {
        throw new Error('No answer received from assistant');
      }

      // Word-by-word streaming effect
      let currentText = '';
      const words = data.answer.split(' ');
      const newAssistantMsg = { role: 'assistant', content: '', sources: data.sources };

      setMessages(prev => [...prev, newAssistantMsg]);

      for (let i = 0; i < words.length; i++) {
        currentText += (i === 0 ? '' : ' ') + words[i];
        setMessages(prev => {
          const updated = [...prev];
          updated[updated.length - 1] = { ...newAssistantMsg, content: currentText };
          return updated;
        });
        await new Promise(r => setTimeout(r, 30 + Math.random() * 40));
      }

      setGeneratingStatus('');
      if (!activeSessionId) setCurrentSessionId(data.session_id);
    } catch (err) {
      console.error(err);
      setGeneratingStatus('Error occurred.');
    } finally {
      setIsTyping(false);
      setTimeout(() => setGeneratingStatus(''), 2000);
    }
    fetchSessions();
  };

  const toggleTheme = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    setRippleOrigin({ x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 });
    setIsThemeTransitioning(true);

    setTimeout(() => {
      setTheme(prev => prev === 'dark' ? 'light' : 'dark');
      setTimeout(() => setIsThemeTransitioning(false), 800);
    }, 400);
  };

  const removeDocument = async (docId) => {
    const res = await fetch(`/api/v1/upload/documents/${docId}`, {
      method: 'DELETE',
      headers: getHeaders()
    });
    if (res.status === 401) return handleLogout();
    fetchDocuments();
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    setUploadProgress(10);
    const formData = new FormData();
    formData.append('file', file);

    setUploadProgress(30);
    try {
      const response = await fetch('/api/v1/upload', {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` },
        body: formData
      });

      if (response.ok) {
        setUploadProgress(100);
        setTimeout(() => {
          setUploadProgress(0);
          fetchDocuments();
        }, 800);
      } else {
        setUploadProgress(0);
      }
    } catch (err) {
      setUploadProgress(0);
    }
  };

  useEffect(() => {
    if (isAuthenticated) {
      fetchSessions();
      fetchDocuments();
    }
  }, [isAuthenticated]);

  // Filtered Sessions
  const filteredSessions = sessions.filter(s =>
    (s.last_message || "New Chat").toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className={`app-container nex-theme ${theme}`}>

      {/* Ripple Animation Element */}
      {isThemeTransitioning && (
        <div
          className="theme-ripple-canvas"
          style={{
            left: rippleOrigin.x,
            top: rippleOrigin.y,
            backgroundColor: theme === 'dark' ? '#f8fafc' : '#06080c'
          }}
        />
      )}

      {/* 1. ICON STRIP */}
      <aside className="icon-sidebar">
        <AnimatePresence>
          {messages.length > 0 && (
            <motion.div
              className="mini-logo-container"
              initial={{ opacity: 0, scale: 0.5 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.5 }}
              transition={{
                duration: 0.6,
                ease: [0.16, 1, 0.3, 1]
              }}
            >
              <FluidSphere size="mini" />
            </motion.div>
          )}
        </AnimatePresence>

        <div className="icon-sidebar-footer" style={{ marginTop: 'auto', padding: '20px 0', display: 'flex', flexDirection: 'column', gap: '20px', alignItems: 'center' }}>
          <button className="nav-icon-link" onClick={handleLogout} title="Logout">
            <LogOut size={20} color="#8e97a4" />
          </button>
        </div>
      </aside>

      {/* 2. HISTORY SIDEBAR */}
      <aside className={`content-sidebar ${!isHistSidebarOpen ? 'redacted' : ''}`}>
        <div className="panel-header">
          <div style={{ display: 'flex', gap: '8px', marginBottom: '16px' }}>
            <button className="new-chat-btn" onClick={createNewChat} style={{ flex: 1 }}>
              <Plus size={18} />
              <span>New Thread</span>
            </button>
            <button className="input-btn" onClick={() => setIsHistSidebarOpen(false)}>
              <ChevronLeft size={16} />
            </button>
          </div>
          <div className="search-box">
            <Search size={16} color="#4b5563" />
            <input
              type="text"
              placeholder="Search history"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
        </div>

        <div className="scroll-area scroll-nice">
          <div className="history-group-title">History</div>
          {filteredSessions.map((s, idx) => {
            const isActive = currentSessionId === s.session_id || (currentSessionId === null && idx === 0 && sessions.length > 0);
            return (
              <div
                key={s.session_id}
                className={`history-item ${currentSessionId === s.session_id ? 'active' : ''}`}
                onClick={() => switchSession(s.session_id)}
              >
                <div className="history-item-top">
                  <MessageSquare size={16} color="#00b4ff" />
                  {editingSessionId === s.session_id ? (
                    <input
                      autoFocus
                      className="rename-input"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      onBlur={() => renameSession(s.session_id)}
                      onKeyDown={(e) => e.key === 'Enter' && renameSession(s.session_id)}
                      onClick={(e) => e.stopPropagation()}
                    />
                  ) : (
                    <span style={{ flex: 1, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {s.last_message || "New Chat"}
                    </span>
                  )}

                  {isActive && (
                    <div style={{ display: 'flex', gap: '4px' }}>
                      <div className="halo-action" onClick={(e) => { e.stopPropagation(); setEditingSessionId(s.session_id); setEditName(s.last_message || ""); }}>
                        <Edit2 className="action-icon-large" />
                      </div>
                      <div className="halo-action" onClick={(e) => { e.stopPropagation(); deleteSession(s.session_id); }}>
                        <Trash2 className="action-icon-large" color="#ef4444" />
                      </div>
                    </div>
                  )}
                </div>
                <div className="history-item-meta">Active chat</div>
              </div>
            );
          })}
        </div>
      </aside>

      {/* 3. MAIN STAGE */}
      <main className="main-stage">
        <div className="stage-top-bar" style={{ display: 'flex', justifyContent: 'center', width: '100%', alignItems: 'center' }}>
          <div className="breadcrumb" style={{ opacity: 0.8, fontSize: '13px', fontWeight: 600 }}>MADdy v2.0</div>
        </div>

        <AnimatePresence>
          {messages.length === 0 ? (
            <motion.div
              key="empty"
              className="empty-hero"
              initial={{ opacity: 1 }}
              exit={{
                opacity: 0,
                transition: { duration: 0.4, ease: [0.16, 1, 0.3, 1] }
              }}
            >
              <motion.div
                initial={{ opacity: 0, scale: 0.8 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.8 }}
                transition={{
                  duration: 0.6,
                  ease: [0.16, 1, 0.3, 1]
                }}
              >
                <FluidSphere />
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: -40 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.8, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
                style={{ width: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center' }}
              >
                <h1 className="hero-title">Hey, I'm MADdy! I'm powered by the enterprise-grade MAD RAG engine.</h1>

                <div className="history-group-title document-insights-title" style={{ width: '100%', maxWidth: '800px', textAlign: 'left' }}>Document Insights</div>
                <div className="agent-grid">
                  <div className="agent-card" onClick={() => handleSendMessage("Summarize the key findings from my uploaded PDFs")}>
                    <div className="agent-icon" style={{ background: '#00b4ff20', color: '#00b4ff' }}><Zap size={24} /></div>
                    <div className="agent-info">
                      <h4>Deep Summarization</h4>
                      <p>Extract core themes and executive summaries from all your documents.</p>
                    </div>
                  </div>
                  <div className="agent-card" onClick={() => handleSendMessage("Find specific data points and extract them into a list")}>
                    <div className="agent-icon" style={{ background: '#a259ff20', color: '#a259ff' }}><Search size={24} /></div>
                    <div className="agent-info">
                      <h4>Data Extraction</h4>
                      <p>Locate specific facts, figures, and technical specs across your knowledge base.</p>
                    </div>
                  </div>
                  <div className="agent-card" onClick={() => handleSendMessage("Verify the information in my documents and provide citations")}>
                    <div className="agent-icon" style={{ background: '#00ff9d20', color: '#00ff9d' }}><ShieldCheck size={24} /></div>
                    <div className="agent-info">
                      <h4>Source Verification</h4>
                      <p>Cross-reference and verify information with precise citations.</p>
                    </div>
                  </div>
                  <div className="agent-card" onClick={() => handleSendMessage("Identify key trends and patterns in my data")}>
                    <div className="agent-icon" style={{ background: '#ff9d0020', color: '#ff9d00' }}><BarChart3 size={24} /></div>
                    <div className="agent-info">
                      <h4>Trend Discovery</h4>
                      <p>Analyze documents to find recurring patterns and emerging trends.</p>
                    </div>
                  </div>
                </div>
              </motion.div>
            </motion.div>
          ) : (
            <motion.div
              key="chat"
              className="chat-viewport scroll-nice"
              initial={{ opacity: 0, y: 50 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
            >
              <AnimatePresence initial={false}>
                {messages.map((msg, idx) => {
                  const isLastAssistant = idx === messages.length - 1 && msg.role === 'assistant';
                  return (
                    <motion.div
                      key={idx}
                      className={`message-row ${msg.role}`}
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                    >
                      <div className="bubble">
                        {isLastAssistant && isTyping && generatingStatus && (
                          <div className="integrated-status-box">
                            <span className="shimmer-text" style={{ fontSize: '13px', marginBottom: '8px', display: 'block' }}>
                              {generatingStatus}
                            </span>
                          </div>
                        )}
                        <SafeMarkdown className="markdown-content">{msg.content}</SafeMarkdown>
                        {msg.sources && msg.sources.length > 0 && (
                          <div style={{ marginTop: '12px', borderTop: '1px solid rgba(255,255,255,0.05)', paddingTop: '8px', fontSize: '11px', color: '#8e97a4' }}>
                            Sources: {msg.sources.map(s => s.filename).join(', ')}
                          </div>
                        )}
                      </div>
                    </motion.div>
                  );
                })}
              </AnimatePresence>
              {isTyping && (messages.length === 0 || messages[messages.length - 1].role !== 'assistant') && (
                <div className="message-row assistant">
                  <div className="bubble">
                    <span className="shimmer-text" style={{ fontSize: '13px' }}>{generatingStatus || 'Thinking...'}</span>
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </motion.div>
          )}
        </AnimatePresence>

        <NexInput
          value={inputValue}
          onChange={setInputValue}
          onSend={handleSendMessage}
          isThinking={isTyping}
        />
      </main>

      {/* 4. ASSET SIDEBAR */}
      <aside className={`asset-sidebar ${!isAssetSidebarOpen ? 'redacted' : ''}`}>
        <div className="panel-header">
          <div style={{ display: 'flex', gap: '8px', marginBottom: '16px', width: '100%', alignItems: 'center' }}>
            <button className="input-btn" onClick={() => setIsAssetSidebarOpen(false)}>
              <ChevronRight size={16} />
            </button>
            <div style={{ flex: 1, display: 'flex', alignItems: 'center', gap: '10px', background: 'rgba(255,255,255,0.03)', border: '1px solid var(--nex-border)', borderRadius: '12px', height: '48px', padding: '0 16px' }}>
              <FileText size={20} color="#a259ff" />
              <span className="kb-row-title">Knowledge Base</span>
            </div>
          </div>

          <label className="new-chat-btn" style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid var(--nex-border)', cursor: 'pointer', marginBottom: '20px', height: '40px' }}>
            <UploadCloud size={16} />
            <span className="sync-label-text">Sync Files</span>
            <input type="file" onChange={handleFileUpload} hidden />
          </label>

          {uploadProgress > 0 && (
            <div className="kb-progress-container">
              <div className="kb-progress-bar" style={{ width: `${uploadProgress}%` }}></div>
            </div>
          )}
        </div>

        <div className="scroll-area scroll-nice">
          <div className="history-group-title" style={{ textAlign: 'center' }}>Assets</div>
          {documents.map(doc => (
            <div key={doc.id} className="asset-card">
              <div className="history-item-top">
                <FileText size={16} color="#8e97a4" />
                <span className="truncate">{doc.filename}</span>
                <div className="halo-action delete" onClick={() => removeDocument(doc.id)}>
                  <Trash2 size={12} />
                </div>
              </div>
            </div>
          ))}
        </div>
      </aside>

      {/* Sidebar Expanders */}
      {!isHistSidebarOpen && (
        <div className="input-btn" style={{ position: 'absolute', left: '80px', top: '24px', zIndex: 100 }} onClick={() => setIsHistSidebarOpen(true)}>
          <ChevronRight size={16} />
        </div>
      )}
      {!isAssetSidebarOpen && (
        <div className="input-btn" style={{ position: 'absolute', right: '16px', top: '24px', zIndex: 100 }} onClick={() => setIsAssetSidebarOpen(true)}>
          <ChevronLeft size={16} />
        </div>
      )}

      {/* --- AUTH MODAL --- */}
      <AnimatePresence>
        {!isAuthenticated && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="auth-overlay"
          >
            <motion.div
              initial={{ scale: 0.9, y: 20 }}
              animate={{ scale: 1, y: 0 }}
              className="nex-panel auth-card"
            >
              <div className="auth-header">
                {authMode === 'register' && (
                  <button
                    className="auth-back-btn"
                    onClick={() => { setAuthMode('login'); setAuthError(''); setAuthMessage(''); }}
                  >
                    <ChevronLeft size={20} />
                  </button>
                )}
                <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '16px' }}>
                  <FluidSphere size="large" />
                </div>
                <h2 style={{ fontSize: '1.5rem', fontWeight: 800 }}>Welcome to Maddy</h2>
                <p style={{ color: '#9ca3af', fontSize: '14px' }}>
                  {authMode === 'login' ? 'Unlocking your knowledge universe.' : 'Start your analytical journey.'}
                </p>
              </div>

              <form onSubmit={handleAuth} className="auth-form">
                <div className="input-group">
                  <label>Username</label>
                  <div className="auth-input-wrapper">
                    <User size={18} className="input-icon" />
                    <input
                      type="text"
                      placeholder="Enter your username"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="input-group">
                  <label>Password</label>
                  <div className="auth-input-wrapper">
                    <Zap size={18} className="input-icon" />
                    <input
                      type="password"
                      placeholder="••••••••"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                    />
                  </div>
                </div>

                {authMessage && (
                  <motion.div
                    initial={{ opacity: 0, y: -10 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="auth-success"
                  >
                    {authMessage}
                  </motion.div>
                )}

                {authError && (
                  <motion.div
                    initial={{ opacity: 0, x: -10 }}
                    animate={{ opacity: 1, x: 0 }}
                    className="auth-error"
                  >
                    {authError}
                  </motion.div>
                )}

                <button type="submit" className="auth-submit" disabled={isAuthLoading}>
                  {isAuthLoading ? <Loader2 className="animate-spin" /> : (authMode === 'login' ? <LogIn size={18} /> : <UserPlus size={18} />)}
                  <span>{authMode === 'login' ? 'Sign In' : 'Create Account'}</span>
                </button>
              </form>

              <div className="auth-footer">
                <button
                  className="ghost-btn"
                  onClick={() => {
                    setAuthMode(authMode === 'login' ? 'register' : 'login');
                    setAuthError('');
                    setAuthMessage('');
                  }}
                >
                  {authMode === 'login' ? "Don't have an account? Sign up" : "Already have an account? Sign In"}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

    </div>
  );
}
