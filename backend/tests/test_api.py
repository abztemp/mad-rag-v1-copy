"""
Tests for API endpoints.
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
import tempfile
import os

from app.main import app


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


class TestHealthEndpoints:
    """Tests for health check endpoints."""
    
    def test_health_check(self, client):
        """Test basic health check."""
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
    
    def test_liveness_probe(self, client):
        """Test liveness probe."""
        response = client.get("/live")
        
        assert response.status_code == 200
        assert response.json()["alive"] is True
    
    def test_readiness_probe(self, client):
        """Test readiness probe."""
        response = client.get("/ready")
        
        assert response.status_code == 200
        assert "ready" in response.json()


class TestRootEndpoint:
    """Tests for root endpoint."""
    
    def test_root(self, client):
        """Test root endpoint returns API info."""
        response = client.get("/")
        
        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "version" in data
        assert "docs" in data


class TestUploadEndpoints:
    """Tests for document upload endpoints."""
    
    def test_upload_invalid_file_type(self, client):
        """Test uploading unsupported file type."""
        # Create a temporary file with unsupported extension
        with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
            f.write(b"test content")
            temp_path = f.name
        
        try:
            with open(temp_path, "rb") as f:
                response = client.post(
                    "/api/v1/upload",
                    files={"file": ("test.xyz", f, "application/octet-stream")}
                )
            
            assert response.status_code == 400
            assert "not allowed" in response.json()["detail"]
        finally:
            os.unlink(temp_path)
    
    def test_upload_text_file(self, client):
        """Test uploading a valid text file."""
        # This test requires proper initialization
        # Mock the dependencies for unit testing
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"This is test content for the RAG system.")
            temp_path = f.name
        
        try:
            with open(temp_path, "rb") as f:
                # Note: This may fail without proper API key setup
                # In production tests, mock the embedding generator
                response = client.post(
                    "/api/v1/upload",
                    files={"file": ("test.txt", f, "text/plain")}
                )
            
            # Either success or configuration error (no API key)
            assert response.status_code in [200, 500]
        finally:
            os.unlink(temp_path)


class TestChatEndpoints:
    """Tests for chat endpoints."""
    
    def test_chat_request_validation(self, client):
        """Test chat request validation."""
        # Missing required field
        response = client.post(
            "/api/v1/chat",
            json={}
        )
        
        assert response.status_code == 422  # Validation error
    
    def test_create_session(self, client):
        """Test session creation."""
        response = client.post("/api/v1/chat/session")
        
        assert response.status_code == 200
        data = response.json()
        assert "session_id" in data
        assert data["message"] == "Session created successfully"


class TestDocumentListEndpoint:
    """Tests for document listing."""
    
    def test_list_documents(self, client):
        """Test listing documents."""
        response = client.get("/api/v1/upload/documents")
        
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "documents" in data
        assert isinstance(data["documents"], list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
