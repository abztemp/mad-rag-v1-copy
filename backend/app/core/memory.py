"""
Conversation memory module for maintaining chat context.
Provides session-based memory with sliding window for long conversations.
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import OrderedDict
import threading
import uuid

from app.config import get_settings
from app.utils.logger import logger


@dataclass
class Message:
    """Represents a single message in conversation."""
    role: str  # 'user' or 'assistant'
    content: str
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConversationSession:
    """Represents a conversation session with its history."""
    session_id: str
    messages: List[Message] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)
    user_id: Optional[str] = None  # Track which user owns this session
    
    def add_message(self, role: str, content: str, metadata: Optional[Dict] = None):
        """Add a message to the conversation."""
        self.messages.append(Message(
            role=role,
            content=content,
            metadata=metadata or {}
        ))
        self.last_activity = datetime.now()
    
    def get_history(self, max_messages: Optional[int] = None) -> List[Dict[str, str]]:
        """Get conversation history in OpenAI format."""
        messages = self.messages
        if max_messages:
            messages = messages[-max_messages:]
        
        return [
            {"role": msg.role, "content": msg.content}
            for msg in messages
        ]
    
    def is_expired(self, timeout_minutes: int) -> bool:
        """Check if session has expired."""
        expiry_time = self.last_activity + timedelta(minutes=timeout_minutes)
        return datetime.now() > expiry_time


class ConversationMemory:
    """
    Thread-safe conversation memory manager.
    
    Features:
    - Session-based memory isolation
    - Automatic session cleanup
    - Sliding window for token management
    - Context summarization for long conversations
    """
    
    def __init__(
        self,
        max_history: Optional[int] = None,
        session_timeout: Optional[int] = None,
        max_sessions: int = 1000
    ):
        """
        Initialize conversation memory.
        
        Args:
            max_history: Maximum messages to keep per session
            session_timeout: Session timeout in minutes
            max_sessions: Maximum concurrent sessions
        """
        settings = get_settings()
        
        self.max_history = max_history or settings.max_history_length
        self.session_timeout = session_timeout or settings.session_timeout_minutes
        self.max_sessions = max_sessions
        
        # Thread-safe session storage using OrderedDict for LRU eviction
        self._sessions: OrderedDict[str, ConversationSession] = OrderedDict()
        self._lock = threading.Lock()
        
        logger.info(
            f"Conversation memory initialized: "
            f"max_history={self.max_history}, "
            f"timeout={self.session_timeout}min"
        )
    
    def create_session(
        self,
        session_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None
    ) -> str:
        """
        Create a new conversation session.
        
        Args:
            session_id: Optional custom session ID
            metadata: Optional session metadata
            user_id: Optional user ID to track session ownership
            
        Returns:
            Session ID
        """
        session_id = session_id or str(uuid.uuid4())
        
        with self._lock:
            # Evict oldest session if at capacity
            if len(self._sessions) >= self.max_sessions:
                oldest_id = next(iter(self._sessions))
                del self._sessions[oldest_id]
                logger.debug(f"Evicted oldest session: {oldest_id}")
            
            session = ConversationSession(
                session_id=session_id,
                metadata=metadata or {},
                user_id=user_id
            )
            self._sessions[session_id] = session
        
        logger.debug(f"Created session: {session_id} for user: {user_id}")
        return session_id
    
    def get_session(self, session_id: str) -> Optional[ConversationSession]:
        """
        Get a conversation session.
        
        Args:
            session_id: Session ID
            
        Returns:
            Session or None if not found/expired
        """
        with self._lock:
            session = self._sessions.get(session_id)
            
            if session is None:
                return None
            
            # Check expiration
            if session.is_expired(self.session_timeout):
                del self._sessions[session_id]
                logger.debug(f"Session expired: {session_id}")
                return None
            
            # Move to end for LRU
            self._sessions.move_to_end(session_id)
            
            return session
    
    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Add a message to a session.
        
        Args:
            session_id: Session ID
            role: Message role ('user' or 'assistant')
            content: Message content
            metadata: Optional message metadata
            
        Returns:
            True if message added, False if session not found
        """
        session = self.get_session(session_id)
        
        if session is None:
            # Auto-create session if not exists
            self.create_session(session_id)
            session = self.get_session(session_id)
        
        session.add_message(role, content, metadata)
        
        # Apply sliding window if needed
        if len(session.messages) > self.max_history:
            self._apply_sliding_window(session)
        
        return True
    
    def get_history(
        self,
        session_id: str,
        max_messages: Optional[int] = None
    ) -> List[Dict[str, str]]:
        """
        Get conversation history for a session.
        
        Args:
            session_id: Session ID
            max_messages: Maximum messages to return
            
        Returns:
            List of messages in OpenAI format
        """
        session = self.get_session(session_id)
        
        if session is None:
            return []
        
        max_messages = max_messages or self.max_history
        return session.get_history(max_messages)
    
    def get_context_string(
        self,
        session_id: str,
        max_messages: Optional[int] = None
    ) -> str:
        """
        Get conversation history as a formatted string.
        
        Useful for including in prompts.
        """
        history = self.get_history(session_id, max_messages)
        
        if not history:
            return ""
        
        lines = []
        for msg in history:
            role = "User" if msg["role"] == "user" else "Assistant"
            lines.append(f"{role}: {msg['content']}")
        
        return "\n\n".join(lines)
    
    def clear_session(self, session_id: str) -> bool:
        """
        Clear all messages from a session.
        
        Args:
            session_id: Session ID
            
        Returns:
            True if session cleared, False if not found
        """
        with self._lock:
            if session_id in self._sessions:
                self._sessions[session_id].messages.clear()
                return True
            return False
    
    def delete_session(self, session_id: str) -> bool:
        """
        Delete a session entirely.
        
        Args:
            session_id: Session ID
            
        Returns:
            True if deleted, False if not found
        """
        with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                return True
            return False
    
    def cleanup_expired(self) -> int:
        """
        Remove all expired sessions.
        
        Returns:
            Number of sessions removed
        """
        with self._lock:
            expired = [
                sid for sid, session in self._sessions.items()
                if session.is_expired(self.session_timeout)
            ]
            
            for sid in expired:
                del self._sessions[sid]
            
            if expired:
                logger.info(f"Cleaned up {len(expired)} expired sessions")
            
            return len(expired)
    
    def _apply_sliding_window(self, session: ConversationSession):
        """
        Apply sliding window to keep conversation within limits.
        
        Keeps the most recent messages and optionally summarizes older ones.
        """
        excess = len(session.messages) - self.max_history
        
        if excess > 0:
            # Remove oldest messages
            session.messages = session.messages[excess:]
            logger.debug(f"Applied sliding window, removed {excess} messages")
    
    @property
    def active_sessions(self) -> int:
        """Get count of active sessions."""
        return len(self._sessions)
    
    def get_all_session_ids(self) -> List[str]:
        """Get all active session IDs."""
        with self._lock:
            return list(self._sessions.keys())
    
    def get_user_sessions(self, user_id: str) -> List[ConversationSession]:
        """
        Get all sessions belonging to a specific user.
        
        SIMPLE EXPLANATION:
        When a user logs in with the same user_id, we can find all their
        past conversations. This lets them pick up where they left off!
        
        Args:
            user_id: The user's unique identifier
            
        Returns:
            List of sessions belonging to this user
        """
        with self._lock:
            return [
                session for session in self._sessions.values()
                if session.user_id == user_id and not session.is_expired(self.session_timeout)
            ]
