"""
FastAPI main application entry point.
Configures the API server with all routes and middleware.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.api.dependencies import init_app_state
from app.api.routes import upload, chat, health, metrics, widget, auth
from app.api.middleware import MetricsMiddleware
from app.core.metrics import get_metrics_collector
from app.utils.logger import setup_logging, logger
from app.models.user import init_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """
    Application lifespan handler.
    
    Runs startup and shutdown logic.
    """
    # Startup
    setup_logging()
    logger.info("Starting RAG Chatbot API...")
    
    # Initialize database
    init_db()
    logger.info("User database initialized")
    
    settings = get_settings()
    
    # Initialize application state
    init_app_state(namespace=settings.default_collection)
    
    logger.info("RAG Chatbot API started successfully")
    logger.info(f"API docs available at: http://localhost:8000/docs")
    
    yield
    
    # Shutdown
    logger.info("Shutting down RAG Chatbot API...")


# ======================
# Create FastAPI App
# ======================

app = FastAPI(
    title="Enterprise RAG Chatbot API",
    description="""
A multi-tenant RAG (Retrieval-Augmented Generation) chatbot API for enterprises.

## Features

- 📄 **Multi-format Document Support**: PDF, DOCX, PPTX, XLSX, images, and more
- 🔍 **Hybrid Search**: Combines semantic and keyword search for accuracy
- 💬 **Conversation Memory**: Maintains context across messages
- 📎 **Source Citations**: Every answer includes document references
- 🏢 **Multi-tenant**: Namespace isolation for different organizations
- ⚡ **Streaming**: Real-time response streaming for low latency

## Quick Start

1. Upload documents via `/api/v1/upload`
2. Chat with your documents via `/api/v1/chat`
3. Use streaming via `/api/v1/chat/stream` for real-time responses

## Authentication

This API is designed to work behind your authentication layer.
Pass tenant/user information via the `namespace` parameter.
    """,
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)


# ======================
# Configure CORS
# ======================

settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add metrics middleware (must be after CORS)
app.add_middleware(MetricsMiddleware)


# ======================
# Register Routes
# ======================

# API v1 routes
API_V1_PREFIX = "/api/v1"

app.include_router(upload.router, prefix=API_V1_PREFIX)
app.include_router(chat.router, prefix=API_V1_PREFIX)
app.include_router(auth.router, prefix=API_V1_PREFIX)  # Auth routes
app.include_router(health.router, prefix=API_V1_PREFIX)
app.include_router(widget.router, prefix=API_V1_PREFIX)  # Widget routes

# Metrics routes
app.include_router(metrics.router)

# Health routes also at root level for easy access
app.include_router(health.router)

# Serve static files (widget.js, demo page) - keep this for widget functionalit
app.mount("/static", StaticFiles(directory="static"), name="static")


# ======================
# Metrics & Info Endpoints
# ======================

@app.get("/api/info")
async def api_info():
    """Root endpoint with API information (Moved from / to allow UI at root)."""
    return {
        "name": "Enterprise RAG Chatbot API",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
        "metrics_api": "/metrics",
        "metrics_dashboard": "/metrics/dashboard"
    }

@app.get("/metrics")
async def get_metrics():
    """Get application performance metrics."""
    metrics_collector = get_metrics_collector()
    return metrics_collector.get_summary()


@app.get("/metrics/cache")
async def get_cache_metrics():
    """Get cache performance metrics."""
    from app.core.cache import get_cache_service
    cache = get_cache_service()
    return cache.get_stats()


@app.get("/metrics/recent")
async def get_recent_metrics(limit: int = 100):
    """Get recent request metrics."""
    metrics_collector = get_metrics_collector()
    return {
        "recent_requests": metrics_collector.get_recent_requests(limit),
        "limit": limit
    }

# ======================
# Serve Frontend (SPA)
# ======================

# Mount static assets if they exist (for production/HF Spaces)
# Mount static assets if they exist (for production/HF Spaces)
# v2: Serve single-file frontend directly from frontend/index.html
frontend_path = "frontend/index.html"
# In Docker, it might be copied to frontend/dist/index.html or similar, let's check both
docker_path = "frontend/dist/index.html"

# Generic catch-all to serve index.html for SPA routing
@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    # Allow API routes to pass through
    if full_path.startswith("api/"):
        return {"error": "Not Found"}
        
    # Check for file
    from fastapi.responses import FileResponse
    
    if os.path.exists(frontend_path):
        return FileResponse(frontend_path)
    elif os.path.exists(docker_path):
        return FileResponse(docker_path)
    # Also check one level up if passing through from uvicorn in backend/
    elif os.path.exists("../frontend/index.html"):
        return FileResponse("../frontend/index.html")
            
    return {"message": "Frontend not found"}

# ======================
# Run with Uvicorn
# ======================

if __name__ == "__main__":
    import uvicorn
    
    # Support PORT env var for Hugging Face Spaces (port 7860)
    port = int(os.environ.get("PORT", 8000))
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        reload=settings.debug
    )
