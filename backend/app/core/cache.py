"""
Cache service for storing repeated queries and responses.
Supports Redis with automatic fallback to in-memory cache.

SIMPLE EXPLANATION:
Think of this like a Post-it note system. When someone asks a question,
we write down the answer. Next time someone asks the same thing, 
we just read the Post-it instead of doing all the work again.
This makes responses 10x faster and saves money on API calls.
"""

import hashlib
import json
import time
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass, field
from collections import OrderedDict
import threading

from app.config import get_settings
from app.utils.logger import logger


@dataclass
class CacheEntry:
    """A single cached response."""
    answer: str
    sources: list
    created_at: float
    hit_count: int = 0


@dataclass
class CacheStats:
    """Cache performance statistics."""
    hits: int = 0
    misses: int = 0
    total_queries: int = 0
    memory_entries: int = 0
    redis_available: bool = False
    
    @property
    def hit_rate(self) -> float:
        """Calculate cache hit percentage."""
        if self.total_queries == 0:
            return 0.0
        return (self.hits / self.total_queries) * 100


class CacheService:
    """
    Smart caching service for RAG responses.
    
    Features:
    - Redis primary storage (if available)
    - In-memory fallback (always works)
    - Automatic cache key generation
    - TTL (time-to-live) for cache entries
    - Hit/miss statistics for monitoring
    
    HOW IT SAVES MONEY:
    - Each LLM API call costs money (OpenAI, Groq, Gemini)
    - Cached responses are FREE to retrieve
    - Common questions get answered from cache = big savings
    """
    
    def __init__(
        self,
        redis_url: Optional[str] = None,
        ttl_seconds: int = 3600,
        max_memory_entries: int = 1000
    ):
        """
        Initialize cache service.
        
        Args:
            redis_url: Redis connection URL (optional)
            ttl_seconds: How long to keep cached answers (1 hour default)
            max_memory_entries: Max entries in memory fallback cache
        """
        settings = get_settings()
        
        self.redis_url = redis_url or getattr(settings, 'redis_url', '')
        self.ttl = ttl_seconds or getattr(settings, 'cache_ttl_seconds', 3600)
        self.max_memory = max_memory_entries
        self.enabled = getattr(settings, 'cache_enabled', True)
        
        # In-memory fallback cache (always available)
        self._memory_cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()
        
        # Statistics tracking
        self._stats = CacheStats()
        
        # Try to connect to Redis
        self._redis = None
        if self.redis_url and self.enabled:
            try:
                import redis
                self._redis = redis.from_url(
                    self.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=2
                )
                # Test connection
                self._redis.ping()
                self._stats.redis_available = True
                logger.info(f"Redis cache connected: {self.redis_url}")
            except Exception as e:
                logger.warning(f"Redis unavailable, using in-memory cache: {e}")
                self._redis = None
        
        if not self._redis:
            logger.info("Using in-memory cache (no Redis)")
    
    def _generate_key(
        self,
        query: str,
        namespace: str = "default",
        user_id: Optional[str] = None
    ) -> str:
        """
        Generate a unique cache key for a query.
        
        We normalize the query (lowercase, strip whitespace) so that:
        "What is your refund policy?" and "what is your refund policy"
        hit the same cache entry.
        """
        # Normalize query for better cache hits
        normalized = query.lower().strip()
        
        # Combine with namespace (different companies get different caches)
        key_data = f"{namespace}:{normalized}"
        
        # Create a short hash for the key
        key_hash = hashlib.sha256(key_data.encode()).hexdigest()[:16]
        
        return f"rag_cache:{namespace}:{key_hash}"
    
    def get(
        self,
        query: str,
        namespace: str = "default",
        user_id: Optional[str] = None
    ) -> Optional[Tuple[str, list]]:
        """
        Try to get a cached response.
        
        Args:
            query: The user's question
            namespace: Company/tenant namespace
            user_id: Optional user ID (not used for cache key currently)
            
        Returns:
            Tuple of (answer, sources) if cached, None if not found
        """
        if not self.enabled:
            return None
        
        self._stats.total_queries += 1
        cache_key = self._generate_key(query, namespace)
        
        # Try Redis first
        if self._redis:
            try:
                data = self._redis.get(cache_key)
                if data:
                    entry = json.loads(data)
                    self._stats.hits += 1
                    logger.debug(f"Cache HIT (Redis): {cache_key}")
                    return entry['answer'], entry['sources']
            except Exception as e:
                logger.warning(f"Redis get error: {e}")
        
        # Fall back to memory cache
        with self._lock:
            if cache_key in self._memory_cache:
                entry = self._memory_cache[cache_key]
                
                # Check if expired
                if time.time() - entry.created_at > self.ttl:
                    del self._memory_cache[cache_key]
                    self._stats.misses += 1
                    return None
                
                # Move to end for LRU
                self._memory_cache.move_to_end(cache_key)
                entry.hit_count += 1
                self._stats.hits += 1
                logger.debug(f"Cache HIT (memory): {cache_key}")
                return entry.answer, entry.sources
        
        self._stats.misses += 1
        logger.debug(f"Cache MISS: {cache_key}")
        return None
    
    def set(
        self,
        query: str,
        answer: str,
        sources: list,
        namespace: str = "default"
    ) -> bool:
        """
        Store a response in the cache.
        
        Args:
            query: The original question
            answer: The generated answer
            sources: Source documents used
            namespace: Company/tenant namespace
            
        Returns:
            True if cached successfully
        """
        if not self.enabled:
            return False
        
        cache_key = self._generate_key(query, namespace)
        cache_data = {
            'answer': answer,
            'sources': sources,
            'timestamp': time.time()
        }
        
        # Try Redis first
        if self._redis:
            try:
                self._redis.setex(
                    cache_key,
                    self.ttl,
                    json.dumps(cache_data)
                )
                logger.debug(f"Cached to Redis: {cache_key}")
                return True
            except Exception as e:
                logger.warning(f"Redis set error: {e}")
        
        # Fall back to memory cache
        with self._lock:
            # Evict oldest if at capacity
            while len(self._memory_cache) >= self.max_memory:
                self._memory_cache.popitem(last=False)
            
            self._memory_cache[cache_key] = CacheEntry(
                answer=answer,
                sources=sources,
                created_at=time.time()
            )
            self._stats.memory_entries = len(self._memory_cache)
            logger.debug(f"Cached to memory: {cache_key}")
        
        return True
    
    def invalidate(self, namespace: str = "default") -> int:
        """
        Clear all cache entries for a namespace.
        
        Useful when documents are updated and old answers are stale.
        
        Returns:
            Number of entries removed
        """
        removed = 0
        prefix = f"rag_cache:{namespace}:"
        
        # Clear from Redis
        if self._redis:
            try:
                keys = self._redis.keys(f"{prefix}*")
                if keys:
                    removed += self._redis.delete(*keys)
            except Exception as e:
                logger.warning(f"Redis invalidate error: {e}")
        
        # Clear from memory
        with self._lock:
            to_remove = [k for k in self._memory_cache if k.startswith(prefix)]
            for key in to_remove:
                del self._memory_cache[key]
                removed += 1
            self._stats.memory_entries = len(self._memory_cache)
        
        logger.info(f"Invalidated {removed} cache entries for namespace: {namespace}")
        return removed
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache performance statistics."""
        self._stats.memory_entries = len(self._memory_cache)
        
        return {
            'enabled': self.enabled,
            'redis_available': self._stats.redis_available,
            'total_queries': self._stats.total_queries,
            'hits': self._stats.hits,
            'misses': self._stats.misses,
            'hit_rate_percent': round(self._stats.hit_rate, 2),
            'memory_entries': self._stats.memory_entries,
            'ttl_seconds': self.ttl
        }


# Global cache instance
_cache_service: Optional[CacheService] = None


def get_cache_service() -> CacheService:
    """Get the global cache service instance."""
    global _cache_service
    if _cache_service is None:
        _cache_service = CacheService()
    return _cache_service


def init_cache_service(**kwargs) -> CacheService:
    """Initialize the global cache service with custom settings."""
    global _cache_service
    _cache_service = CacheService(**kwargs)
    return _cache_service
