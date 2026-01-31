"""
API dependencies for dependency injection.
Provides shared instances of RAG components.
"""

from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import get_settings, Settings
from app.core.rag_engine import RAGEngine
from app.core.memory import ConversationMemory
from app.models.user import User, get_db
from app.vectorstore.store import VectorStore
from app.vectorstore.embeddings import EmbeddingGenerator
from app.processing.loader import DocumentLoader
from app.processing.chunker import TextChunker
from app.processing.ocr import OCRProcessor
from app.processing.vision import VisionProcessor
from app.utils.logger import logger


class AppState:
    """
    Application state holding shared component instances.
    
    Lazy-loads components on first access.
    """
    
    def __init__(self):
        self._rag_engine: Optional[RAGEngine] = None
        self._vector_store: Optional[VectorStore] = None
        self._embedding_generator: Optional[EmbeddingGenerator] = None
        self._document_loader: Optional[DocumentLoader] = None
        self._chunker: Optional[TextChunker] = None
        self._memory: Optional[ConversationMemory] = None
        self._ocr_processor: Optional[OCRProcessor] = None
        self._vision_processor: Optional[VisionProcessor] = None
        self._namespace: str = "default"
    
    def initialize(self, namespace: str = "default"):
        """Initialize all components for a given namespace."""
        self._namespace = namespace
        logger.info(f"Initializing app state with namespace: {namespace}")
        
        # Pre-initialize critical components
        _ = self.rag_engine
        logger.info("App state initialized successfully")
    
    @property
    def settings(self) -> Settings:
        """Get application settings."""
        return get_settings()
    
    @property
    def embedding_generator(self) -> EmbeddingGenerator:
        """Get or create embedding generator."""
        if self._embedding_generator is None:
            self._embedding_generator = EmbeddingGenerator()
        return self._embedding_generator
    
    @property
    def vector_store(self) -> VectorStore:
        """Get or create vector store."""
        if self._vector_store is None:
            self._vector_store = VectorStore(
                namespace=self._namespace,
                embedding_generator=self.embedding_generator
            )
        return self._vector_store
    
    @property
    def memory(self) -> ConversationMemory:
        """Get or create conversation memory."""
        if self._memory is None:
            self._memory = ConversationMemory()
        return self._memory
    
    @property
    def rag_engine(self) -> RAGEngine:
        """Get or create RAG engine."""
        if self._rag_engine is None:
            self._rag_engine = RAGEngine(
                vector_store=self.vector_store,
                memory=self.memory,
                namespace=self._namespace
            )
        return self._rag_engine
    
    @property
    def ocr_processor(self) -> OCRProcessor:
        """Get or create OCR processor."""
        if self._ocr_processor is None:
            self._ocr_processor = OCRProcessor()
        return self._ocr_processor
    
    @property
    def vision_processor(self) -> VisionProcessor:
        """Get or create vision processor."""
        if self._vision_processor is None:
            self._vision_processor = VisionProcessor()
        return self._vision_processor
    
    @property
    def document_loader(self) -> DocumentLoader:
        """Get or create document loader."""
        if self._document_loader is None:
            self._document_loader = DocumentLoader(
                ocr_processor=self.ocr_processor if self.ocr_processor.is_available else None,
                vision_processor=self.vision_processor if self.vision_processor.is_available else None
            )
        return self._document_loader
    
    @property
    def chunker(self) -> TextChunker:
        """Get or create text chunker."""
        if self._chunker is None:
            self._chunker = TextChunker()
        return self._chunker
    
    def set_namespace(self, namespace: str):
        """
        Switch to a different namespace/tenant.
        
        This resets the vector store and RAG engine for the new namespace.
        """
        if namespace != self._namespace:
            self._namespace = namespace
            self._vector_store = None
            self._rag_engine = None
            logger.info(f"Switched to namespace: {namespace}")


# Global app state instance
_app_state: Optional[AppState] = None


def get_app_state() -> AppState:
    """Get the global app state instance."""
    global _app_state
    if _app_state is None:
        _app_state = AppState()
    return _app_state


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/v1/auth/login")

def get_current_user(
    token: str = Depends(oauth2_scheme), 
    db: Session = Depends(get_db)
) -> User:
    """Validate token and return current user."""
    settings = get_settings()
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token, settings.auth_secret_key, algorithms=[settings.auth_algorithm]
        )
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
        
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise credentials_exception
        
    return user


def init_app_state(namespace: str = "default") -> AppState:
    """Initialize the global app state."""
    global _app_state
    _app_state = AppState()
    _app_state.initialize(namespace)
    return _app_state
