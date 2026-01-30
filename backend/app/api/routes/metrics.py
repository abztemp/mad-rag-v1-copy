"""
Routes for metrics dashboard and API.
"""

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from app.core.metrics import get_metrics_collector

router = APIRouter()


@router.get("/metrics/dashboard", response_class=HTMLResponse)
async def metrics_dashboard():
    """Serve metrics dashboard HTML."""
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>RAG Chatbot - Performance Metrics</title>
        <style>
            * {
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }
            
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: #333;
                padding: 20px;
                min-height: 100vh;
            }
            
            .container {
                max-width: 1400px;
                margin: 0 auto;
            }
            
            header {
                color: white;
                margin-bottom: 30px;
                padding: 20px;
                background: rgba(0, 0, 0, 0.2);
                border-radius: 8px;
            }
            
            h1 {
                font-size: 2.5em;
                margin-bottom: 10px;
            }
            
            .timestamp {
                color: rgba(255, 255, 255, 0.8);
                font-size: 0.9em;
            }
            
            .controls {
                display: flex;
                gap: 10px;
                margin-top: 20px;
            }
            
            button {
                background: white;
                border: none;
                padding: 10px 20px;
                border-radius: 4px;
                cursor: pointer;
                font-weight: 600;
                transition: all 0.3s ease;
            }
            
            button:hover {
                background: #f0f0f0;
                transform: translateY(-2px);
            }
            
            button.active {
                background: #667eea;
                color: white;
            }
            
            .metrics-grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
                gap: 20px;
                margin-bottom: 30px;
            }
            
            .metric-card {
                background: white;
                padding: 25px;
                border-radius: 8px;
                box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
                transition: transform 0.3s ease, box-shadow 0.3s ease;
            }
            
            .metric-card:hover {
                transform: translateY(-5px);
                box-shadow: 0 8px 12px rgba(0, 0, 0, 0.15);
            }
            
            .metric-label {
                font-size: 0.85em;
                color: #666;
                text-transform: uppercase;
                letter-spacing: 0.5px;
                margin-bottom: 8px;
                font-weight: 600;
            }
            
            .metric-value {
                font-size: 2em;
                font-weight: 700;
                color: #667eea;
                margin-bottom: 5px;
            }
            
            .metric-unit {
                font-size: 0.75em;
                color: #999;
                font-weight: 400;
            }
            
            .status {
                display: inline-block;
                padding: 4px 12px;
                border-radius: 20px;
                font-size: 0.8em;
                font-weight: 600;
                margin-top: 10px;
            }
            
            .status.healthy {
                background: #d4edda;
                color: #155724;
            }
            
            .status.warning {
                background: #fff3cd;
                color: #856404;
            }
            
            .table-section {
                background: white;
                padding: 30px;
                border-radius: 8px;
                box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
                margin-bottom: 30px;
            }
            
            .table-section h2 {
                margin-bottom: 20px;
                color: #333;
                font-size: 1.5em;
            }
            
            table {
                width: 100%;
                border-collapse: collapse;
            }
            
            th {
                background: #f8f9fa;
                padding: 15px;
                text-align: left;
                font-weight: 600;
                color: #333;
                border-bottom: 2px solid #dee2e6;
            }
            
            td {
                padding: 15px;
                border-bottom: 1px solid #dee2e6;
            }
            
            tr:hover {
                background: #f8f9fa;
            }
            
            .endpoint-name {
                font-family: 'Monaco', 'Menlo', monospace;
                background: #f5f5f5;
                padding: 4px 8px;
                border-radius: 4px;
                font-size: 0.9em;
                color: #d63384;
            }
            
            .latency-badge {
                display: inline-block;
                padding: 4px 12px;
                border-radius: 4px;
                font-size: 0.9em;
                font-weight: 600;
            }
            
            .latency-fast {
                background: #d4edda;
                color: #155724;
            }
            
            .latency-medium {
                background: #fff3cd;
                color: #856404;
            }
            
            .latency-slow {
                background: #f8d7da;
                color: #721c24;
            }
            
            .loading {
                text-align: center;
                padding: 40px;
                color: white;
            }
            
            .spinner {
                display: inline-block;
                width: 40px;
                height: 40px;
                border: 4px solid rgba(255, 255, 255, 0.3);
                border-top-color: white;
                border-radius: 50%;
                animation: spin 1s linear infinite;
            }
            
            @keyframes spin {
                to { transform: rotate(360deg); }
            }
            
            .refresh-info {
                color: rgba(255, 255, 255, 0.9);
                font-size: 0.9em;
                margin-top: 10px;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <header>
                <h1>📊 RAG Chatbot Performance Dashboard</h1>
                <p class="timestamp">Last updated: <span id="lastUpdate">Loading...</span></p>
                <div class="controls">
                    <button onclick="refreshMetrics()" class="active">Refresh Now</button>
                    <button onclick="toggleAutoRefresh()" id="autoRefreshBtn">Enable Auto-Refresh</button>
                </div>
                <p class="refresh-info">Auto-refresh: <span id="refreshStatus">Disabled</span> | Interval: 5 seconds</p>
            </header>
            
            <div id="metricsContent">
                <div class="loading">
                    <div class="spinner"></div>
                    <p>Loading metrics...</p>
                </div>
            </div>
        </div>
        
        <script>
            let autoRefreshEnabled = false;
            let autoRefreshInterval = null;
            
            async function refreshMetrics() {
                try {
                    const response = await fetch('/metrics');
                    const data = await response.json();
                    renderMetrics(data);
                    document.getElementById('lastUpdate').textContent = new Date().toLocaleTimeString();
                } catch (error) {
                    console.error('Error fetching metrics:', error);
                    document.getElementById('metricsContent').innerHTML = 
                        '<div class="loading"><p>Error loading metrics. Please try again.</p></div>';
                }
            }
            
            function renderMetrics(data) {
                const html = `
                    <div class="metrics-grid">
                        <div class="metric-card">
                            <div class="metric-label">Total Requests</div>
                            <div class="metric-value">${data.total_requests}</div>
                            <div class="status ${data.success_rate > 95 ? 'healthy' : 'warning'}">
                                Success Rate: ${data.success_rate}%
                            </div>
                        </div>
                        
                        <div class="metric-card">
                            <div class="metric-label">Average Latency</div>
                            <div class="metric-value">${data.avg_latency_ms.toFixed(2)}<span class="metric-unit">ms</span></div>
                        </div>
                        
                        <div class="metric-card">
                            <div class="metric-label">P50 Latency</div>
                            <div class="metric-value">${data.p50_latency_ms.toFixed(2)}<span class="metric-unit">ms</span></div>
                        </div>
                        
                        <div class="metric-card">
                            <div class="metric-label">P95 Latency</div>
                            <div class="metric-value">${data.p95_latency_ms.toFixed(2)}<span class="metric-unit">ms</span></div>
                        </div>
                        
                        <div class="metric-card">
                            <div class="metric-label">P99 Latency</div>
                            <div class="metric-value">${data.p99_latency_ms.toFixed(2)}<span class="metric-unit">ms</span></div>
                        </div>
                        
                        <div class="metric-card">
                            <div class="metric-label">Server Uptime</div>
                            <div class="metric-value">${formatUptime(data.uptime_seconds)}</div>
                        </div>
                    </div>
                    
                    ${renderEndpointMetrics(data.endpoints)}
                    ${renderNamespaceMetrics(data.namespaces)}
                `;
                
                document.getElementById('metricsContent').innerHTML = html;
            }
            
            function renderEndpointMetrics(endpoints) {
                if (Object.keys(endpoints).length === 0) {
                    return '';
                }
                
                const rows = Object.entries(endpoints).map(([endpoint, metrics]) => {
                    const latencyClass = metrics.avg_latency_ms < 200 ? 'latency-fast' : 
                                       metrics.avg_latency_ms < 500 ? 'latency-medium' : 'latency-slow';
                    
                    return `
                        <tr>
                            <td><span class="endpoint-name">${endpoint}</span></td>
                            <td>${metrics.requests}</td>
                            <td>${metrics.success_rate}%</td>
                            <td><span class="latency-badge ${latencyClass}">${metrics.avg_latency_ms.toFixed(2)} ms</span></td>
                            <td>${metrics.min_latency_ms.toFixed(2)} ms</td>
                            <td>${metrics.max_latency_ms.toFixed(2)} ms</td>
                        </tr>
                    `;
                }).join('');
                
                return `
                    <div class="table-section">
                        <h2>📍 Endpoint Performance</h2>
                        <table>
                            <thead>
                                <tr>
                                    <th>Endpoint</th>
                                    <th>Requests</th>
                                    <th>Success Rate</th>
                                    <th>Avg Latency</th>
                                    <th>Min Latency</th>
                                    <th>Max Latency</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${rows}
                            </tbody>
                        </table>
                    </div>
                `;
            }
            
            function renderNamespaceMetrics(namespaces) {
                if (Object.keys(namespaces).length === 0) {
                    return '';
                }
                
                const rows = Object.entries(namespaces).map(([namespace, metrics]) => `
                    <tr>
                        <td><strong>${namespace}</strong></td>
                        <td>${metrics.requests}</td>
                        <td>${metrics.success_rate}%</td>
                        <td>${metrics.avg_latency_ms.toFixed(2)} ms</td>
                    </tr>
                `).join('');
                
                return `
                    <div class="table-section">
                        <h2>🏢 Namespace Performance</h2>
                        <table>
                            <thead>
                                <tr>
                                    <th>Namespace</th>
                                    <th>Requests</th>
                                    <th>Success Rate</th>
                                    <th>Avg Latency</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${rows}
                            </tbody>
                        </table>
                    </div>
                `;
            }
            
            function formatUptime(seconds) {
                const days = Math.floor(seconds / 86400);
                const hours = Math.floor((seconds % 86400) / 3600);
                const mins = Math.floor((seconds % 3600) / 60);
                
                if (days > 0) return `${days}d ${hours}h`;
                if (hours > 0) return `${hours}h ${mins}m`;
                return `${mins}m`;
            }
            
            function toggleAutoRefresh() {
                autoRefreshEnabled = !autoRefreshEnabled;
                const btn = document.getElementById('autoRefreshBtn');
                const status = document.getElementById('refreshStatus');
                
                if (autoRefreshEnabled) {
                    btn.classList.add('active');
                    status.textContent = 'Enabled';
                    autoRefreshInterval = setInterval(refreshMetrics, 5000);
                    refreshMetrics();
                } else {
                    btn.classList.remove('active');
                    status.textContent = 'Disabled';
                    if (autoRefreshInterval) clearInterval(autoRefreshInterval);
                }
            }
            
            // Initial load
            refreshMetrics();
        </script>
    </body>
    </html>
    """
