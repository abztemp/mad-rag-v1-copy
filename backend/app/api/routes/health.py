"""
Health check API routes.
Provides system status and monitoring endpoints.
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import get_settings
from app.api.dependencies import get_app_state
from app.utils.logger import logger


router = APIRouter(tags=["Health"])


# ======================
# Response Models
# ======================

class HealthResponse(BaseModel):
    """Basic health check response."""
    status: str
    timestamp: str
    version: str = "0.1.0"


class DetailedHealthResponse(BaseModel):
    """Detailed health check with component status."""
    status: str
    timestamp: str
    version: str = "0.1.0"
    components: Dict[str, Any]
    stats: Dict[str, Any]


# ======================
# API Endpoints
# ======================

@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """
    Basic health check endpoint.
    
    Returns the service status for load balancers and monitoring.
    """
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat()
    )


@router.get("/health/detailed", response_model=DetailedHealthResponse)
async def detailed_health_check() -> DetailedHealthResponse:
    """
    Detailed health check with component status.
    
    Checks:
    - Vector store connectivity
    - LLM API availability
    - Memory system status
    - Document counts
    """
    app_state = get_app_state()
    settings = get_settings()
    
    components = {}
    stats = {}
    overall_status = "healthy"
    
    # Check vector store
    try:
        doc_count = app_state.vector_store.count()
        components["vector_store"] = {
            "status": "healthy",
            "type": "chromadb",
            "namespace": app_state.vector_store.namespace
        }
        stats["document_chunks"] = doc_count
    except Exception as e:
        components["vector_store"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        overall_status = "degraded"
    
    # Check LLM configuration
    try:
        llm_provider = settings.llm_provider
        llm_configured = False
        
        if llm_provider == "groq" and settings.groq_api_key:
            llm_configured = True
        elif llm_provider == "gemini" and settings.gemini_api_key:
            llm_configured = True
        elif llm_provider == "openai" and settings.openai_api_key:
            llm_configured = True
        
        if llm_configured:
            components["llm"] = {
                "status": "configured",
                "provider": llm_provider,
                "model": settings.llm_model
            }
        else:
            components["llm"] = {
                "status": "not_configured",
                "error": f"API key not set for {llm_provider}"
            }
            overall_status = "degraded"
    except Exception as e:
        components["llm"] = {
            "status": "error",
            "error": str(e)
        }
        overall_status = "degraded"
    
    # Check embedding configuration
    try:
        components["embeddings"] = {
            "status": "configured",
            "model": settings.embedding_model,
            "dimension": app_state.embedding_generator.dimension
        }
    except Exception as e:
        components["embeddings"] = {
            "status": "error",
            "error": str(e)
        }
        overall_status = "degraded"
    
    # Check conversation memory
    try:
        active_sessions = app_state.memory.active_sessions
        components["memory"] = {
            "status": "healthy"
        }
        stats["active_sessions"] = active_sessions
    except Exception as e:
        components["memory"] = {
            "status": "error",
            "error": str(e)
        }
    
    # Check OCR availability
    try:
        components["ocr"] = {
            "status": "available" if app_state.ocr_processor.is_available else "unavailable"
        }
    except Exception:
        components["ocr"] = {"status": "unavailable"}
    
    # Check vision availability
    try:
        components["vision"] = {
            "status": "available" if app_state.vision_processor.is_available else "unavailable"
        }
    except Exception:
        components["vision"] = {"status": "unavailable"}
    
    # Add configuration stats
    stats["config"] = {
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "top_k": settings.top_k,
        "max_history": settings.max_history_length
    }
    
    return DetailedHealthResponse(
        status=overall_status,
        timestamp=datetime.now().isoformat(),
        components=components,
        stats=stats
    )


@router.get("/ready")
async def readiness_check() -> dict:
    """
    Kubernetes-style readiness probe.
    
    Returns 200 if the service is ready to accept traffic.
    """
    app_state = get_app_state()
    
    try:
        # Quick check that critical components are initialized
        _ = app_state.vector_store
        _ = app_state.rag_engine
        
        return {"ready": True}
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return {"ready": False, "error": str(e)}


@router.get("/live")
async def liveness_check() -> dict:
    """
    Kubernetes-style liveness probe.
    
    Returns 200 if the service is alive.
    """
    return {"alive": True}
