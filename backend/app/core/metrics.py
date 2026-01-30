"""
Performance metrics collection and tracking.

Tracks latency, throughput, and other performance metrics for the RAG system.
"""

import time
from typing import Dict, List, Optional
from collections import defaultdict
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import threading


@dataclass
class RequestMetric:
    """Single request metric data."""
    timestamp: float
    endpoint: str
    method: str
    status_code: int
    latency_ms: float
    namespace: str = "default"


class MetricsCollector:
    """
    Collects and aggregates performance metrics.
    
    Thread-safe metrics collection with in-memory storage.
    """
    
    def __init__(self, max_requests: int = 10000):
        """Initialize metrics collector."""
        self.max_requests = max_requests
        self.requests: List[RequestMetric] = []
        self._lock = threading.RLock()
        self.start_time = time.time()
    
    def record_request(
        self,
        endpoint: str,
        method: str,
        status_code: int,
        latency_ms: float,
        namespace: str = "default"
    ) -> None:
        """Record a request metric."""
        with self._lock:
            metric = RequestMetric(
                timestamp=time.time(),
                endpoint=endpoint,
                method=method,
                status_code=status_code,
                latency_ms=latency_ms,
                namespace=namespace
            )
            self.requests.append(metric)
            
            # Keep only recent requests to prevent memory bloat
            if len(self.requests) > self.max_requests:
                self.requests = self.requests[-self.max_requests:]
    
    def get_summary(self) -> Dict:
        """Get overall metrics summary."""
        with self._lock:
            if not self.requests:
                return {
                    "total_requests": 0,
                    "success_rate": 0.0,
                    "avg_latency_ms": 0.0,
                    "p50_latency_ms": 0.0,
                    "p95_latency_ms": 0.0,
                    "p99_latency_ms": 0.0,
                    "uptime_seconds": int(time.time() - self.start_time),
                    "endpoints": {},
                    "namespaces": {}
                }
            
            latencies = [r.latency_ms for r in self.requests]
            latencies.sort()
            
            success_count = sum(1 for r in self.requests if 200 <= r.status_code < 300)
            
            # Calculate percentiles
            def percentile(data: List[float], p: int) -> float:
                if not data:
                    return 0.0
                idx = int(len(data) * (p / 100.0))
                return data[min(idx, len(data) - 1)]
            
            return {
                "total_requests": len(self.requests),
                "success_rate": round(success_count / len(self.requests) * 100, 2),
                "avg_latency_ms": round(sum(latencies) / len(latencies), 2),
                "p50_latency_ms": round(percentile(latencies, 50), 2),
                "p95_latency_ms": round(percentile(latencies, 95), 2),
                "p99_latency_ms": round(percentile(latencies, 99), 2),
                "uptime_seconds": int(time.time() - self.start_time),
                "endpoints": self._get_endpoint_metrics(),
                "namespaces": self._get_namespace_metrics()
            }
    
    def _get_endpoint_metrics(self) -> Dict:
        """Get metrics grouped by endpoint."""
        endpoints = defaultdict(list)
        
        for req in self.requests:
            key = f"{req.method} {req.endpoint}"
            endpoints[key].append(req)
        
        result = {}
        for endpoint, reqs in endpoints.items():
            latencies = [r.latency_ms for r in reqs]
            success = sum(1 for r in reqs if 200 <= r.status_code < 300)
            result[endpoint] = {
                "requests": len(reqs),
                "success_rate": round(success / len(reqs) * 100, 2),
                "avg_latency_ms": round(sum(latencies) / len(latencies), 2),
                "min_latency_ms": round(min(latencies), 2),
                "max_latency_ms": round(max(latencies), 2),
            }
        
        return result
    
    def _get_namespace_metrics(self) -> Dict:
        """Get metrics grouped by namespace."""
        namespaces = defaultdict(list)
        
        for req in self.requests:
            namespaces[req.namespace].append(req)
        
        result = {}
        for namespace, reqs in namespaces.items():
            latencies = [r.latency_ms for r in reqs]
            success = sum(1 for r in reqs if 200 <= r.status_code < 300)
            result[namespace] = {
                "requests": len(reqs),
                "success_rate": round(success / len(reqs) * 100, 2),
                "avg_latency_ms": round(sum(latencies) / len(latencies), 2),
            }
        
        return result
    
    def get_recent_requests(self, limit: int = 100) -> List[Dict]:
        """Get recent requests."""
        with self._lock:
            recent = self.requests[-limit:]
            return [asdict(r) for r in recent]


# Global metrics instance
_metrics_collector: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    """Get or create global metrics collector."""
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector
