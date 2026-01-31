"""
Configuration management for the RAG chatbot.
Uses Pydantic Settings for type-safe environment variable handling.
"""

from functools import lru_cache
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    
    All settings can be overridden via environment variables or .env file.
    """
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # ======================
    # LLM Configuration
    # ======================
    # Provider: 'openai', 'gemini', or 'groq'
    llm_provider: str = "groq"
    
    # Single API keys (backward compatible)
    openai_api_key: str = ""
    gemini_api_key: str = ""
    groq_api_key: str = ""
    
    # Multiple API keys (comma-separated) for failover support
    openai_api_keys: str = ""
    gemini_api_keys: str = ""
    groq_api_keys: str = ""
    
    # LLM model names
    llm_model: str = "llama-3.3-70b-versatile"  # Groq default; or gpt-4o-mini (OpenAI), gemini-2.0-flash (Gemini)
    embedding_model: str = "gemini-embedding-001"  # Still use Gemini for embeddings (free)
    
    # Temperature for LLM responses (0 = deterministic, 1 = creative)
    llm_temperature: float = 0.1
    
    # Max tokens for LLM response
    llm_max_tokens: int = 2048
    
    # ======================
    # RAG Configuration
    # ======================
    # Chunk size in characters for text splitting
    chunk_size: int = 1000
    
    # Overlap between chunks to preserve context
    chunk_overlap: int = 200
    
    # Number of chunks to retrieve for each query
    top_k: int = 5
    
    # Number of chunks after re-ranking
    top_k_rerank: int = 3
    
    # Similarity threshold (0-1) for filtering results
    similarity_threshold: float = 0.5
    
    # ======================
    # Vector Store Configuration
    # ======================
    vectordb_path: str = "./data/vectordb"
    
    # Default collection name for single-tenant mode
    default_collection: str = "default"
    
    # ======================
    # Storage Configuration
    # ======================
    upload_path: str = "./data/uploads"
    
    # Maximum file size in MB
    max_file_size_mb: int = 50
    
    # Allowed file extensions
    allowed_extensions: List[str] = [
        "pdf", "docx", "doc", "pptx", "ppt", 
        "xlsx", "xls", "txt", "md", "csv",
        "png", "jpg", "jpeg", "gif", "bmp", "tiff"
    ]
    
    # ======================
    # Server Configuration
    # ======================
    debug: bool = False
    
    # CORS origins (comma-separated string in env, parsed to list)
    cors_origins: str = "*"
    
    # API rate limiting (requests per minute per client)
    rate_limit_rpm: int = 60
    
    # ======================
    # Vision Configuration
    # ======================
    # Enable vision processing for images
    enable_vision: bool = True
    
    # Vision model to use
    vision_model: str = "gemini-1.5-flash"
    
    # ======================
    # Conversation Configuration
    # ======================
    # Maximum conversation history to keep
    max_history_length: int = 10
    
    # Session timeout in minutes
    session_timeout_minutes: int = 30
    
    # ======================
    # Redis Cache Configuration
    # ======================
    redis_url: str = ""
    cache_ttl_seconds: int = 3600  # 1 hour default
    cache_enabled: bool = True
    
    # ======================
    # Authentication Configuration
    # ======================
    auth_secret_key: str = "supersecretkeyforlocaltesting_changeinprod"
    auth_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 hours
    
    # ======================
    # Widget Configuration
    # ======================
    widget_secret_key: str = ""
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins from comma-separated string."""
        if self.cors_origins == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",")]
    
    def _parse_keys(self, multi_key: str, single_key: str) -> List[str]:
        """Parse comma-separated keys, falling back to single key."""
        keys = []
        if multi_key:
            keys = [k.strip() for k in multi_key.split(",") if k.strip()]
        if not keys and single_key:
            keys = [single_key.strip()]
        return keys
    
    @property
    def openai_keys(self) -> List[str]:
        """Get all OpenAI API keys (multi-key first, then single key fallback)."""
        return self._parse_keys(self.openai_api_keys, self.openai_api_key)
    
    @property
    def gemini_keys(self) -> List[str]:
        """Get all Gemini API keys (multi-key first, then single key fallback)."""
        return self._parse_keys(self.gemini_api_keys, self.gemini_api_key)
    
    @property
    def groq_keys(self) -> List[str]:
        """Get all Groq API keys (multi-key first, then single key fallback)."""
        return self._parse_keys(self.groq_api_keys, self.groq_api_key)


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.
    
    Using lru_cache ensures settings are loaded only once.
    """
    return Settings()
