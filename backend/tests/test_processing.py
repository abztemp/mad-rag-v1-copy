"""
Tests for document processing pipeline.
"""

import pytest
from pathlib import Path
import tempfile
import os

from app.processing.loader import DocumentLoader, Document
from app.processing.chunker import TextChunker, Chunk


class TestDocumentLoader:
    """Tests for DocumentLoader class."""
    
    def test_load_text_file(self, tmp_path):
        """Test loading a plain text file."""
        # Create test file
        test_file = tmp_path / "test.txt"
        test_content = "This is a test document.\nWith multiple lines."
        test_file.write_text(test_content)
        
        # Load document
        loader = DocumentLoader()
        docs = loader.load(str(test_file))
        
        assert len(docs) == 1
        assert docs[0].content == test_content
        assert docs[0].metadata["filename"] == "test.txt"
        assert docs[0].metadata["format"] == "txt"
    
    def test_unsupported_format(self, tmp_path):
        """Test that unsupported formats raise ValueError."""
        test_file = tmp_path / "test.xyz"
        test_file.write_text("content")
        
        loader = DocumentLoader()
        
        with pytest.raises(ValueError, match="Unsupported file format"):
            loader.load(str(test_file))
    
    def test_file_not_found(self):
        """Test that missing files raise FileNotFoundError."""
        loader = DocumentLoader()
        
        with pytest.raises(FileNotFoundError):
            loader.load("/nonexistent/file.txt")


class TestTextChunker:
    """Tests for TextChunker class."""
    
    def test_basic_chunking(self):
        """Test basic text chunking."""
        chunker = TextChunker(chunk_size=100, chunk_overlap=20)
        
        text = "This is a test. " * 20  # Long enough to create multiple chunks
        chunks = chunker.chunk_text(text)
        
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk.content) <= 150  # Allow some overflow for word boundaries
    
    def test_empty_text(self):
        """Test chunking empty text."""
        chunker = TextChunker()
        chunks = chunker.chunk_text("")
        
        assert len(chunks) == 0
    
    def test_short_text(self):
        """Test text shorter than chunk size."""
        chunker = TextChunker(chunk_size=1000, chunk_overlap=100)
        
        text = "Short text."
        chunks = chunker.chunk_text(text)
        
        assert len(chunks) == 1
        assert chunks[0].content == text
    
    def test_metadata_preservation(self):
        """Test that metadata is preserved in chunks."""
        chunker = TextChunker(chunk_size=50, chunk_overlap=10)
        
        metadata = {"source": "test.txt", "page": 1}
        text = "This is some text that will be chunked into pieces."
        
        chunks = chunker.chunk_text(text, metadata)
        
        for chunk in chunks:
            assert chunk.metadata["source"] == "test.txt"
            assert chunk.metadata["page"] == 1
    
    def test_chunk_documents(self):
        """Test chunking multiple documents."""
        chunker = TextChunker(chunk_size=50, chunk_overlap=10)
        
        docs = [
            Document(content="Document one content here.", metadata={"filename": "doc1.txt"}),
            Document(content="Document two content here.", metadata={"filename": "doc2.txt"})
        ]
        
        chunks = chunker.chunk_documents(docs)
        
        assert len(chunks) >= 2
        assert all(chunk.chunk_id is not None for chunk in chunks)


class TestOCRProcessor:
    """Tests for OCR processor (requires Tesseract)."""
    
    def test_ocr_availability(self):
        """Test OCR processor initialization."""
        from app.processing.ocr import OCRProcessor
        
        processor = OCRProcessor()
        # OCR may or may not be available depending on system
        assert isinstance(processor.is_available, bool)


class TestVisionProcessor:
    """Tests for Vision processor (requires API key)."""
    
    def test_vision_initialization(self):
        """Test vision processor initialization."""
        from app.processing.vision import VisionProcessor
        
        # With a dummy API key, should initialize (actual calls would fail)
        processor = VisionProcessor(api_key="test-key")
        assert processor.model == "gpt-4o-mini"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
