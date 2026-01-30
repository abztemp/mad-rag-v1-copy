/**
 * Enterprise RAG Chatbot Widget
 * 
 * SIMPLE EXPLANATION:
 * This is a tiny chat bubble that businesses can add to their websites.
 * Just paste a few lines of code, and boom - you have a smart chatbot!
 * 
 * HOW TO USE:
 * Add this to your website's HTML:
 * 
 * <script 
 *   src="https://your-api-url/static/widget.js"
 *   data-bot-key="your-bot-key"
 *   data-position="right"
 *   data-theme="light"
 * ></script>
 * 
 * That's it! A chat bubble will appear on your site.
 */

(function() {
    'use strict';
    
    // ==================================
    // Configuration
    // ==================================
    
    const script = document.currentScript;
    const config = {
        botKey: script.getAttribute('data-bot-key'),
        position: script.getAttribute('data-position') || 'right',
        theme: script.getAttribute('data-theme') || 'light',
        apiUrl: script.getAttribute('data-api-url') || script.src.replace('/static/widget.js', ''),
        primaryColor: script.getAttribute('data-primary-color') || '#6366f1',
        title: script.getAttribute('data-title') || 'Chat Support',
        placeholder: script.getAttribute('data-placeholder') || 'Type your message...',
        welcomeMessage: script.getAttribute('data-welcome') || 'Hi! How can I help you today?'
    };
    
    if (!config.botKey) {
        console.error('RAG Widget: Missing data-bot-key attribute');
        return;
    }
    
    // ==================================
    // Styles
    // ==================================
    
    const styles = `
        #rag-widget-container {
            position: fixed;
            bottom: 20px;
            ${config.position}: 20px;
            z-index: 999999;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        }
        
        #rag-widget-button {
            width: 60px;
            height: 60px;
            border-radius: 50%;
            background: ${config.primaryColor};
            border: none;
            cursor: pointer;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.2);
            display: flex;
            align-items: center;
            justify-content: center;
            transition: transform 0.2s, box-shadow 0.2s;
        }
        
        #rag-widget-button:hover {
            transform: scale(1.1);
            box-shadow: 0 6px 25px rgba(0, 0, 0, 0.3);
        }
        
        #rag-widget-button svg {
            width: 28px;
            height: 28px;
            fill: white;
        }
        
        #rag-widget-panel {
            position: absolute;
            bottom: 80px;
            ${config.position}: 0;
            width: 380px;
            max-width: calc(100vw - 40px);
            height: 500px;
            max-height: calc(100vh - 120px);
            background: ${config.theme === 'dark' ? '#1f2937' : 'white'};
            border-radius: 16px;
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.2);
            display: none;
            flex-direction: column;
            overflow: hidden;
            animation: slideUp 0.3s ease;
        }
        
        @keyframes slideUp {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }
        
        #rag-widget-panel.open {
            display: flex;
        }
        
        #rag-widget-header {
            background: ${config.primaryColor};
            color: white;
            padding: 16px 20px;
            display: flex;
            align-items: center;
            justify-content: space-between;
        }
        
        #rag-widget-header h3 {
            margin: 0;
            font-size: 16px;
            font-weight: 600;
        }
        
        #rag-widget-close {
            background: none;
            border: none;
            color: white;
            cursor: pointer;
            font-size: 24px;
            line-height: 1;
            opacity: 0.8;
            transition: opacity 0.2s;
        }
        
        #rag-widget-close:hover {
            opacity: 1;
        }
        
        #rag-widget-messages {
            flex: 1;
            overflow-y: auto;
            padding: 16px;
            background: ${config.theme === 'dark' ? '#111827' : '#f9fafb'};
        }
        
        .rag-message {
            max-width: 85%;
            padding: 12px 16px;
            margin-bottom: 12px;
            border-radius: 16px;
            font-size: 14px;
            line-height: 1.5;
            word-wrap: break-word;
        }
        
        .rag-message.user {
            background: ${config.primaryColor};
            color: white;
            margin-left: auto;
            border-bottom-right-radius: 4px;
        }
        
        .rag-message.assistant {
            background: ${config.theme === 'dark' ? '#374151' : 'white'};
            color: ${config.theme === 'dark' ? '#f9fafb' : '#1f2937'};
            margin-right: auto;
            border-bottom-left-radius: 4px;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        }
        
        .rag-message.typing {
            display: flex;
            gap: 4px;
        }
        
        .rag-message.typing span {
            width: 8px;
            height: 8px;
            background: ${config.theme === 'dark' ? '#9ca3af' : '#6b7280'};
            border-radius: 50%;
            animation: bounce 1.4s infinite ease-in-out;
        }
        
        .rag-message.typing span:nth-child(1) { animation-delay: -0.32s; }
        .rag-message.typing span:nth-child(2) { animation-delay: -0.16s; }
        
        @keyframes bounce {
            0%, 80%, 100% { transform: scale(0); }
            40% { transform: scale(1); }
        }
        
        #rag-widget-input-container {
            padding: 12px 16px;
            background: ${config.theme === 'dark' ? '#1f2937' : 'white'};
            border-top: 1px solid ${config.theme === 'dark' ? '#374151' : '#e5e7eb'};
            display: flex;
            gap: 8px;
        }
        
        #rag-widget-input {
            flex: 1;
            padding: 12px 16px;
            border: 1px solid ${config.theme === 'dark' ? '#374151' : '#e5e7eb'};
            border-radius: 24px;
            font-size: 14px;
            outline: none;
            background: ${config.theme === 'dark' ? '#374151' : '#f9fafb'};
            color: ${config.theme === 'dark' ? '#f9fafb' : '#1f2937'};
            transition: border-color 0.2s;
        }
        
        #rag-widget-input:focus {
            border-color: ${config.primaryColor};
        }
        
        #rag-widget-send {
            width: 44px;
            height: 44px;
            border-radius: 50%;
            background: ${config.primaryColor};
            border: none;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            transition: opacity 0.2s;
        }
        
        #rag-widget-send:disabled {
            opacity: 0.5;
            cursor: not-allowed;
        }
        
        #rag-widget-send svg {
            width: 20px;
            height: 20px;
            fill: white;
        }
        
        .rag-sources {
            margin-top: 8px;
            font-size: 12px;
            color: ${config.theme === 'dark' ? '#9ca3af' : '#6b7280'};
        }
        
        .rag-sources summary {
            cursor: pointer;
        }
        
        .rag-cache-badge {
            font-size: 10px;
            background: #10b981;
            color: white;
            padding: 2px 6px;
            border-radius: 4px;
            margin-left: 6px;
        }

        @media (max-width: 480px) {
            #rag-widget-panel {
                width: calc(100vw - 40px);
                height: calc(100vh - 120px);
            }
        }
    `;
    
    // ==================================
    // Widget HTML
    // ==================================
    
    const widgetHTML = `
        <div id="rag-widget-container">
            <button id="rag-widget-button" aria-label="Open chat">
                <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                    <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm0 14H6l-2 2V4h16v12z"/>
                </svg>
            </button>
            <div id="rag-widget-panel">
                <div id="rag-widget-header">
                    <h3>${config.title}</h3>
                    <button id="rag-widget-close">&times;</button>
                </div>
                <div id="rag-widget-messages"></div>
                <div id="rag-widget-input-container">
                    <input 
                        type="text" 
                        id="rag-widget-input" 
                        placeholder="${config.placeholder}"
                    />
                    <button id="rag-widget-send">
                        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                            <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z"/>
                        </svg>
                    </button>
                </div>
            </div>
        </div>
    `;
    
    // ==================================
    // Initialize Widget
    // ==================================
    
    function init() {
        // Inject styles
        const styleEl = document.createElement('style');
        styleEl.textContent = styles;
        document.head.appendChild(styleEl);
        
        // Inject HTML
        document.body.insertAdjacentHTML('beforeend', widgetHTML);
        
        // Get elements
        const button = document.getElementById('rag-widget-button');
        const panel = document.getElementById('rag-widget-panel');
        const closeBtn = document.getElementById('rag-widget-close');
        const input = document.getElementById('rag-widget-input');
        const sendBtn = document.getElementById('rag-widget-send');
        const messages = document.getElementById('rag-widget-messages');
        
        let sessionId = null;
        let isLoading = false;
        
        // Toggle panel
        button.addEventListener('click', () => {
            panel.classList.toggle('open');
            if (panel.classList.contains('open')) {
                input.focus();
                if (messages.children.length === 0) {
                    addMessage(config.welcomeMessage, 'assistant');
                }
            }
        });
        
        closeBtn.addEventListener('click', () => {
            panel.classList.remove('open');
        });
        
        // Send message
        async function sendMessage() {
            const text = input.value.trim();
            if (!text || isLoading) return;
            
            input.value = '';
            addMessage(text, 'user');
            
            isLoading = true;
            sendBtn.disabled = true;
            const typingEl = addTypingIndicator();
            
            try {
                const response = await fetch(`${config.apiUrl}/api/v1/widget/chat`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Bot-Key': config.botKey
                    },
                    body: JSON.stringify({
                        message: text,
                        session_id: sessionId
                    })
                });
                
                if (!response.ok) {
                    const error = await response.json();
                    throw new Error(error.detail || 'Failed to send message');
                }
                
                const data = await response.json();
                sessionId = data.session_id;
                
                typingEl.remove();
                addMessage(data.answer, 'assistant', data.from_cache, data.sources);
                
            } catch (error) {
                typingEl.remove();
                addMessage(`Sorry, something went wrong: ${error.message}`, 'assistant');
            } finally {
                isLoading = false;
                sendBtn.disabled = false;
            }
        }
        
        sendBtn.addEventListener('click', sendMessage);
        input.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendMessage();
        });
        
        function addMessage(text, role, fromCache = false, sources = null) {
            const div = document.createElement('div');
            div.className = `rag-message ${role}`;
            div.textContent = text;
            
            if (fromCache && role === 'assistant') {
                const badge = document.createElement('span');
                badge.className = 'rag-cache-badge';
                badge.textContent = '⚡ Instant';
                div.appendChild(badge);
            }
            
            if (sources && sources.length > 0 && role === 'assistant') {
                const sourcesDiv = document.createElement('details');
                sourcesDiv.className = 'rag-sources';
                sourcesDiv.innerHTML = `
                    <summary>📎 ${sources.length} source${sources.length > 1 ? 's' : ''}</summary>
                    <ul style="margin: 8px 0 0 0; padding-left: 16px;">
                        ${sources.map(s => `<li>${s.filename}${s.page ? ` (p.${s.page})` : ''}</li>`).join('')}
                    </ul>
                `;
                div.appendChild(sourcesDiv);
            }
            
            messages.appendChild(div);
            messages.scrollTop = messages.scrollHeight;
            return div;
        }
        
        function addTypingIndicator() {
            const div = document.createElement('div');
            div.className = 'rag-message assistant typing';
            div.innerHTML = '<span></span><span></span><span></span>';
            messages.appendChild(div);
            messages.scrollTop = messages.scrollHeight;
            return div;
        }
    }
    
    // Wait for DOM ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
