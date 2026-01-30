"""
Metrics middleware for tracking request performance.
"""

import time
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.metrics import get_metrics_collector


class MetricsMiddleware(BaseHTTPMiddleware):
    """Middleware to track request latency and performance metrics."""
    
    def __init__(self, app: ASGIApp):
        """Initialize metrics middleware."""
        super().__init__(app)
        self.metrics = get_metrics_collector()
    
    async def dispatch(self, request: Request, call_next):
        """Track request metrics."""
        # Skip metrics endpoint itself to avoid recursion
        if request.url.path == "/metrics":
            return await call_next(request)
        
        start_time = time.time()
        
        try:
            response = await call_next(request)
        except Exception as e:
            # Record failed request
            latency_ms = (time.time() - start_time) * 1000
            namespace = request.query_params.get("namespace", "default")
            self.metrics.record_request(
                endpoint=request.url.path,
                method=request.method,
                status_code=500,
                latency_ms=latency_ms,
                namespace=namespace
            )
            raise
        
        # Record successful request
        latency_ms = (time.time() - start_time) * 1000
        namespace = request.query_params.get("namespace", "default")
        
        self.metrics.record_request(
            endpoint=request.url.path,
            method=request.method,
            status_code=response.status_code,
            latency_ms=latency_ms,
            namespace=namespace
        )
        
        # Add latency header to response
        response.headers["X-Process-Time"] = str(latency_ms)
        
        return response
