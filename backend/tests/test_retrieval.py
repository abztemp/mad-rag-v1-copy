"""
Tests for retrieval functionality.
"""

import pytest
from unittest.mock import MagicMock, patch

from app.core.memory import ConversationMemory, Message


class TestConversationMemory:
    """Tests for ConversationMemory class."""
    
    def test_create_session(self):
        """Test session creation."""
        memory = ConversationMemory()
        session_id = memory.create_session()
        
        assert session_id is not None
        assert len(session_id) == 36  # UUID format
    
    def test_add_message(self):
        """Test adding messages to session."""
        memory = ConversationMemory()
        session_id = memory.create_session()
        
        memory.add_message(session_id, "user", "Hello")
        memory.add_message(session_id, "assistant", "Hi there!")
        
        history = memory.get_history(session_id)
        
        assert len(history) == 2
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "Hello"
        assert history[1]["role"] == "assistant"
    
    def test_auto_create_session(self):
        """Test that session is auto-created if not exists."""
        memory = ConversationMemory()
        
        result = memory.add_message("new-session-id", "user", "Hello")
        
        assert result is True
        history = memory.get_history("new-session-id")
        assert len(history) == 1
    
    def test_sliding_window(self):
        """Test sliding window functionality."""
        memory = ConversationMemory(max_history=3)
        session_id = memory.create_session()
        
        # Add more messages than max_history
        for i in range(5):
            memory.add_message(session_id, "user", f"Message {i}")
        
        history = memory.get_history(session_id)
        
        # Should only keep last 3 messages
        assert len(history) <= 3
    
    def test_clear_session(self):
        """Test clearing a session."""
        memory = ConversationMemory()
        session_id = memory.create_session()
        
        memory.add_message(session_id, "user", "Hello")
        memory.clear_session(session_id)
        
        history = memory.get_history(session_id)
        assert len(history) == 0
    
    def test_delete_session(self):
        """Test deleting a session."""
        memory = ConversationMemory()
        session_id = memory.create_session()
        
        memory.add_message(session_id, "user", "Hello")
        result = memory.delete_session(session_id)
        
        assert result is True
        assert memory.get_session(session_id) is None
    
    def test_get_context_string(self):
        """Test getting history as formatted string."""
        memory = ConversationMemory()
        session_id = memory.create_session()
        
        memory.add_message(session_id, "user", "What is RAG?")
        memory.add_message(session_id, "assistant", "RAG stands for Retrieval-Augmented Generation.")
        
        context = memory.get_context_string(session_id)
        
        assert "User: What is RAG?" in context
        assert "Assistant: RAG stands for" in context


class TestHybridRetriever:
    """Tests for HybridRetriever class (with mocks)."""
    
    @patch('app.core.retriever.VectorStore')
    def test_retriever_initialization(self, mock_store):
        """Test retriever initialization."""
        from app.core.retriever import HybridRetriever
        
        mock_store_instance = MagicMock()
        retriever = HybridRetriever(
            vector_store=mock_store_instance,
            enable_reranking=False
        )
        
        assert retriever.vector_store == mock_store_instance
        assert retriever.enable_reranking is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
