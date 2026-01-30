"""
Embedding generation module.
Supports both OpenAI and Gemini embedding models with automatic key failover.
"""

from typing import List, Optional
import hashlib
import sys
from pathlib import Path

from app.config import get_settings
from app.utils.logger import logger

# Add api-proxy to path for importing
_api_proxy_path = Path(__file__).parent.parent.parent.parent / "api-proxy"
if str(_api_proxy_path) not in sys.path:
    sys.path.insert(0, str(_api_proxy_path))


class EmbeddingGenerator:
    """
    Generate embeddings for text using OpenAI or Gemini models.
    
    Features:
    - Automatic API key rotation with failover
    - Batch processing for efficiency
    - Caching to avoid redundant API calls
    - Provider-agnostic interface
    """
    
    # Maximum batch size for efficiency
    BATCH_SIZE = 100
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None
    ):
        """
        Initialize embedding generator.
        
        Args:
            api_key: API key (default from config) - can be single or comma-separated
            model: Embedding model name (default from config)
            provider: 'openai', 'gemini', or 'groq' (default from config)
        """
        settings = get_settings()
        
        # For embeddings, prefer Gemini (free) over LLM provider when available
        self.provider = provider or ("gemini" if settings.gemini_keys else settings.llm_provider)
        self.model = model or settings.embedding_model
        
        # Determine keys to use
        if api_key:
            # If single key provided, use it
            keys = [k.strip() for k in api_key.split(",") if k.strip()]
        else:
            # Get keys from config
            if self.provider == "gemini":
                keys = settings.gemini_keys
            elif self.provider in ["groq", "openai"]:
                # Groq doesn't have embeddings, use OpenAI
                self.provider = "openai"
                keys = settings.openai_keys
            else:
                keys = settings.openai_keys
        
        if not keys:
            raise ValueError(f"No API keys available for {self.provider} embeddings")
        
        # Initialize proxy client with automatic failover
        self._init_proxy_client(keys)
        
        # Simple in-memory cache for embeddings
        self._cache = {}
        
        logger.info(
            f"Embedding generator initialized: provider={self.provider}, "
            f"model={self.model}, keys={len(keys)}"
        )
    
    def _init_proxy_client(self, keys: List[str]):
        """Initialize proxy client with automatic failover."""
        try:
            from proxy_client import EmbeddingProxyClient
            self.proxy_client = EmbeddingProxyClient(
                provider=self.provider,
                keys=keys,
                model=self.model
            )
            self._dimension = self.proxy_client.dimension
            self._use_proxy = True
            logger.info(f"Using proxy client for {self.provider} embeddings with {len(keys)} keys")
        except ImportError as e:
            logger.warning(f"Proxy client not available, falling back to direct client: {e}")
            self._use_proxy = False
            self._fallback_init(keys[0] if keys else None)
    
    def _fallback_init(self, api_key: Optional[str]):
        """Fallback initialization using direct API clients (no failover)."""
        if self.provider == "gemini":
            import google.generativeai as genai
            if not api_key:
                raise ValueError("Gemini API key is required for embeddings")
            genai.configure(api_key=api_key)
            self.client = genai
            self._dimension = 768
        else:
            from openai import OpenAI
            if not api_key:
                raise ValueError("OpenAI API key is required for embeddings")
            self.client = OpenAI(api_key=api_key)
            dimensions = {
                "text-embedding-3-small": 1536,
                "text-embedding-3-large": 3072,
                "text-embedding-ada-002": 1536,
            }
            self._dimension = dimensions.get(self.model, 1536)
    
    @property
    def dimension(self) -> int:
        """Get the embedding dimension for the current model."""
        return self._dimension
    
    def embed_text(self, text: str, use_cache: bool = True) -> List[float]:
        """
        Generate embedding for a single text.
        
        Args:
            text: Text to embed
            use_cache: Whether to use cached embeddings
            
        Returns:
            List of floats representing the embedding vector
        """
        if not text or not text.strip():
            logger.warning("Empty text provided for embedding")
            return [0.0] * self.dimension
        
        # Check cache
        if use_cache:
            cache_key = self._get_cache_key(text)
            if cache_key in self._cache:
                logger.debug("Cache hit for embedding")
                return self._cache[cache_key]
        
        try:
            # Use proxy client if available (provides automatic key failover)
            if self._use_proxy:
                embedding = self.proxy_client.embed(text)
            elif self.provider == "gemini":
                embedding = self._embed_gemini(text)
            else:
                embedding = self._embed_openai(text)
            
            # Cache the result
            if use_cache:
                self._cache[cache_key] = embedding
            
            return embedding
            
        except Exception as e:
            logger.error(f"Embedding generation failed: {e}")
            raise
    
    def _embed_gemini(self, text: str) -> List[float]:
        """Generate embedding using Gemini (fallback, no failover)."""
        result = self.client.embed_content(
            model=f"models/{self.model}",
            content=text,
            task_type="retrieval_document"
        )
        return result['embedding']
    
    def _embed_openai(self, text: str) -> List[float]:
        """Generate embedding using OpenAI (fallback, no failover)."""
        response = self.client.embeddings.create(
            model=self.model,
            input=text,
            encoding_format="float"
        )
        return response.data[0].embedding
    
    def embed_texts(
        self,
        texts: List[str],
        use_cache: bool = True,
        show_progress: bool = False
    ) -> List[List[float]]:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of texts to embed
            use_cache: Whether to use cached embeddings
            show_progress: Whether to log progress
            
        Returns:
            List of embedding vectors
        """
        if not texts:
            return []
        
        embeddings = []
        texts_to_embed = []
        cache_indices = {}
        
        # Check cache for each text
        for i, text in enumerate(texts):
            if not text or not text.strip():
                cache_indices[i] = [0.0] * self.dimension
                continue
            
            if use_cache:
                cache_key = self._get_cache_key(text)
                if cache_key in self._cache:
                    cache_indices[i] = self._cache[cache_key]
                else:
                    texts_to_embed.append((i, text))
            else:
                texts_to_embed.append((i, text))
        
        if show_progress:
            logger.info(
                f"Embedding {len(texts_to_embed)} texts "
                f"(cache hits: {len(cache_indices)})"
            )
        
        # Embed non-cached texts
        if texts_to_embed:
            for batch_start in range(0, len(texts_to_embed), self.BATCH_SIZE):
                batch = texts_to_embed[batch_start:batch_start + self.BATCH_SIZE]
                batch_texts = [t[1] for t in batch]
                batch_indices = [t[0] for t in batch]
                
                try:
                    if self.provider == "gemini":
                        batch_embeddings = self._batch_embed_gemini(batch_texts)
                    else:
                        batch_embeddings = self._batch_embed_openai(batch_texts)
                    
                    for j, embedding in enumerate(batch_embeddings):
                        idx = batch_indices[j]
                        cache_indices[idx] = embedding
                        
                        if use_cache:
                            cache_key = self._get_cache_key(batch_texts[j])
                            self._cache[cache_key] = embedding
                    
                    if show_progress:
                        progress = min(
                            batch_start + self.BATCH_SIZE,
                            len(texts_to_embed)
                        )
                        logger.info(
                            f"Embedded {progress}/{len(texts_to_embed)} texts"
                        )
                        
                except Exception as e:
                    logger.error(f"Batch embedding failed: {e}")
                    for idx in batch_indices:
                        if idx not in cache_indices:
                            cache_indices[idx] = [0.0] * self.dimension
        
        # Reconstruct embeddings in original order
        embeddings = [
            cache_indices.get(i, [0.0] * self.dimension)
            for i in range(len(texts))
        ]
        
        return embeddings
    
    def _batch_embed_gemini(self, texts: List[str]) -> List[List[float]]:
        """Batch embed using Gemini."""
        embeddings = []
        for text in texts:
            result = self.client.embed_content(
                model=f"models/{self.model}",
                content=text,
                task_type="retrieval_document"
            )
            embeddings.append(result['embedding'])
        return embeddings
    
    def _batch_embed_openai(self, texts: List[str]) -> List[List[float]]:
        """Batch embed using OpenAI."""
        response = self.client.embeddings.create(
            model=self.model,
            input=texts,
            encoding_format="float"
        )
        return [data.embedding for data in response.data]
    
    def _get_cache_key(self, text: str) -> str:
        """Generate a cache key for text."""
        return hashlib.md5(
            f"{self.provider}:{self.model}:{text}".encode()
        ).hexdigest()
    
    def clear_cache(self):
        """Clear the embedding cache."""
        self._cache.clear()
        logger.info("Embedding cache cleared")
