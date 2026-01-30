"""
Bot Key Management System for Widget Authentication.

SIMPLE EXPLANATION:
Think of bot keys like restaurant keycards. Each business gets their own
unique card (bot key). When someone uses their widget, the keycard tells
us which company's chatbot to use. This keeps Company A's data separate
from Company B's data.

WHY IS THIS IMPORTANT?
- Security: Only authorized websites can use your chatbot
- Multi-tenant: Each company's bot only accesses their documents
- Tracking: Know which company is making requests
"""

import hashlib
import secrets
import time
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime
import threading

from app.config import get_settings
from app.utils.logger import logger


@dataclass
class BotKey:
    """
    Represents a bot key for widget authentication.
    
    SIMPLE EXPLANATION:
    This is like an ID card for a company's chatbot.
    It contains:
    - key: The secret code (like a password)
    - namespace: Which company's documents to use
    - allowed_origins: Which websites can use this widget
    """
    key: str
    namespace: str
    name: str  # Friendly name for the bot
    allowed_origins: List[str] = field(default_factory=list)  # ["https://company.com"]
    created_at: datetime = field(default_factory=datetime.now)
    is_active: bool = True
    rate_limit_rpm: int = 60  # Requests per minute limit
    metadata: Dict[str, Any] = field(default_factory=dict)


class BotKeyManager:
    """
    Manages bot keys for multi-tenant widget access.
    
    SIMPLE EXPLANATION:
    This is like a security guard with a list of valid keycards.
    When someone tries to use a widget, we check:
    1. Is their keycard valid?
    2. Are they coming from an allowed website?
    3. Are they making too many requests?
    """
    
    def __init__(self):
        """Initialize bot key manager."""
        self._keys: Dict[str, BotKey] = {}
        self._lock = threading.Lock()
        self._request_counts: Dict[str, List[float]] = {}  # For rate limiting
        
        settings = get_settings()
        self._secret_key = settings.widget_secret_key or secrets.token_hex(32)
        
        logger.info("Bot key manager initialized")
    
    def generate_key(
        self,
        namespace: str,
        name: str,
        allowed_origins: Optional[List[str]] = None,
        rate_limit_rpm: int = 60,
        metadata: Optional[Dict[str, Any]] = None
    ) -> BotKey:
        """
        Generate a new bot key for a company.
        
        SIMPLE EXPLANATION:
        Create a new ID card for a company's chatbot widget.
        
        Args:
            namespace: Company's unique identifier (their document storage)
            name: Friendly name (e.g., "Acme Corp Support Bot")
            allowed_origins: Websites allowed to use this widget
            rate_limit_rpm: Max requests per minute (prevents abuse)
            metadata: Extra info like company email, plan, etc.
            
        Returns:
            The new BotKey object
        """
        # Generate a unique, secure key
        raw_key = f"{namespace}:{secrets.token_hex(16)}:{time.time()}"
        key_hash = hashlib.sha256(
            (raw_key + self._secret_key).encode()
        ).hexdigest()[:32]
        
        # Format as readable key: bk_xxxx_xxxx_xxxx
        formatted_key = f"bk_{key_hash[:8]}_{key_hash[8:16]}_{key_hash[16:24]}"
        
        bot_key = BotKey(
            key=formatted_key,
            namespace=namespace,
            name=name,
            allowed_origins=allowed_origins or ["*"],  # Default: allow all
            rate_limit_rpm=rate_limit_rpm,
            metadata=metadata or {}
        )
        
        with self._lock:
            self._keys[formatted_key] = bot_key
        
        logger.info(f"Generated bot key for namespace '{namespace}': {name}")
        return bot_key
    
    def validate_key(
        self,
        key: str,
        origin: Optional[str] = None
    ) -> Optional[BotKey]:
        """
        Validate a bot key and check origin.
        
        SIMPLE EXPLANATION:
        Check if the keycard is valid and the person is from an allowed building.
        
        Args:
            key: The bot key to validate
            origin: The website making the request
            
        Returns:
            BotKey if valid, None if invalid
        """
        with self._lock:
            bot_key = self._keys.get(key)
        
        if not bot_key:
            logger.warning(f"Invalid bot key attempted: {key[:10]}...")
            return None
        
        if not bot_key.is_active:
            logger.warning(f"Inactive bot key used: {key[:10]}...")
            return None
        
        # Check origin if specified and not wildcard
        if origin and "*" not in bot_key.allowed_origins:
            if not any(self._origin_matches(origin, allowed) for allowed in bot_key.allowed_origins):
                logger.warning(f"Origin not allowed: {origin} for key {key[:10]}...")
                return None
        
        return bot_key
    
    def _origin_matches(self, origin: str, allowed: str) -> bool:
        """Check if origin matches allowed pattern."""
        if allowed == "*":
            return True
        # Simple matching - could be enhanced with wildcards
        return origin.startswith(allowed) or origin == allowed
    
    def check_rate_limit(self, key: str) -> bool:
        """
        Check if a bot key has exceeded its rate limit.
        
        Returns:
            True if within limit, False if exceeded
        """
        bot_key = self._keys.get(key)
        if not bot_key:
            return False
        
        now = time.time()
        window = 60  # 1 minute window
        
        with self._lock:
            if key not in self._request_counts:
                self._request_counts[key] = []
            
            # Remove old timestamps
            self._request_counts[key] = [
                ts for ts in self._request_counts[key]
                if now - ts < window
            ]
            
            if len(self._request_counts[key]) >= bot_key.rate_limit_rpm:
                logger.warning(f"Rate limit exceeded for key: {key[:10]}...")
                return False
            
            self._request_counts[key].append(now)
        
        return True
    
    def get_key(self, key: str) -> Optional[BotKey]:
        """Get a bot key by its value."""
        return self._keys.get(key)
    
    def list_keys(self, namespace: Optional[str] = None) -> List[BotKey]:
        """List all bot keys, optionally filtered by namespace."""
        with self._lock:
            keys = list(self._keys.values())
        
        if namespace:
            keys = [k for k in keys if k.namespace == namespace]
        
        return keys
    
    def revoke_key(self, key: str) -> bool:
        """
        Revoke a bot key (deactivate it).
        
        Returns:
            True if revoked, False if not found
        """
        with self._lock:
            if key in self._keys:
                self._keys[key].is_active = False
                logger.info(f"Revoked bot key: {key[:10]}...")
                return True
        return False
    
    def delete_key(self, key: str) -> bool:
        """
        Permanently delete a bot key.
        
        Returns:
            True if deleted, False if not found
        """
        with self._lock:
            if key in self._keys:
                del self._keys[key]
                logger.info(f"Deleted bot key: {key[:10]}...")
                return True
        return False


# Global bot key manager instance
_bot_key_manager: Optional[BotKeyManager] = None


def get_bot_key_manager() -> BotKeyManager:
    """Get the global bot key manager instance."""
    global _bot_key_manager
    if _bot_key_manager is None:
        _bot_key_manager = BotKeyManager()
    return _bot_key_manager
