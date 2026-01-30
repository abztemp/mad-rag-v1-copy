"""
Text chunking module for splitting documents into manageable pieces.
Implements semantic-aware chunking with configurable overlap.
"""

from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
import re

from app.config import get_settings
from app.utils.logger import logger


@dataclass
class Chunk:
    """
    Represents a text chunk with content and metadata.
    
    Attributes:
        content: The chunk text content
        metadata: Inherited and chunk-specific metadata
        chunk_id: Unique identifier for the chunk
    """
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    chunk_id: Optional[str] = None


class TextChunker:
    """
    Smart text chunker that preserves context and semantic meaning.
    
    Features:
    - Configurable chunk size and overlap
    - Respects sentence and paragraph boundaries
    - Preserves metadata from source documents
    """
    
    # Sentence ending patterns
    SENTENCE_ENDINGS = re.compile(r'(?<=[.!?])\s+')
    
    # Paragraph separator
    PARAGRAPH_SEP = re.compile(r'\n\s*\n')
    
    def __init__(
        self,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None
    ):
        """
        Initialize the chunker with size parameters.
        
        Args:
            chunk_size: Maximum characters per chunk (default from config)
            chunk_overlap: Overlap characters between chunks (default from config)
        """
        settings = get_settings()
        
        self.chunk_size = chunk_size or settings.chunk_size
        self.chunk_overlap = chunk_overlap or settings.chunk_overlap
        
        # Validate parameters
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Chunk overlap must be less than chunk size")
        
        logger.debug(
            f"Chunker initialized: size={self.chunk_size}, overlap={self.chunk_overlap}"
        )
    
    def chunk_text(
        self,
        text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> List[Chunk]:
        """
        Split text into overlapping chunks.
        
        Args:
            text: The text to chunk
            metadata: Optional metadata to attach to each chunk
            
        Returns:
            List of Chunk objects
        """
        if not text or not text.strip():
            return []
        
        metadata = metadata or {}
        
        # Clean and normalize text
        text = self._normalize_text(text)
        
        # Split into semantic units (paragraphs, then sentences)
        units = self._split_into_units(text)
        
        # Combine units into chunks respecting size limits
        chunks = self._combine_units_into_chunks(units, metadata)
        
        logger.debug(f"Created {len(chunks)} chunks from text of length {len(text)}")
        
        return chunks
    
    def chunk_documents(self, documents: List) -> List[Chunk]:
        """
        Chunk multiple documents, preserving their metadata.
        
        Args:
            documents: List of Document objects
            
        Returns:
            List of all chunks from all documents
        """
        all_chunks = []
        
        for doc in documents:
            chunks = self.chunk_text(doc.content, doc.metadata)
            all_chunks.extend(chunks)
        
        # Assign unique IDs to chunks
        for i, chunk in enumerate(all_chunks):
            source = chunk.metadata.get("filename", "unknown")
            chunk.chunk_id = f"{source}_chunk_{i}"
            chunk.metadata["chunk_index"] = i
        
        logger.info(f"Created {len(all_chunks)} total chunks from {len(documents)} documents")
        
        return all_chunks
    
    def _normalize_text(self, text: str) -> str:
        """Normalize text for consistent processing."""
        # Replace multiple whitespace with single space
        text = re.sub(r'[ \t]+', ' ', text)
        
        # Normalize line endings
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        # Remove excessive newlines (more than 2)
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        return text.strip()
    
    def _split_into_units(self, text: str) -> List[str]:
        """
        Split text into semantic units (paragraphs/sentences).
        
        Larger texts are split by paragraphs, then by sentences if needed.
        """
        # First split by paragraphs
        paragraphs = self.PARAGRAPH_SEP.split(text)
        
        units = []
        
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            
            # If paragraph fits in chunk, keep it as one unit
            if len(para) <= self.chunk_size:
                units.append(para)
            else:
                # Split long paragraphs by sentences
                sentences = self.SENTENCE_ENDINGS.split(para)
                
                for sentence in sentences:
                    sentence = sentence.strip()
                    if sentence:
                        # If single sentence is too long, force split
                        if len(sentence) > self.chunk_size:
                            units.extend(self._force_split(sentence))
                        else:
                            units.append(sentence)
        
        return units
    
    def _force_split(self, text: str) -> List[str]:
        """Force split text that exceeds chunk size at word boundaries."""
        words = text.split()
        parts = []
        current = []
        current_len = 0
        
        for word in words:
            word_len = len(word) + 1  # +1 for space
            
            if current_len + word_len > self.chunk_size and current:
                parts.append(' '.join(current))
                current = [word]
                current_len = len(word)
            else:
                current.append(word)
                current_len += word_len
        
        if current:
            parts.append(' '.join(current))
        
        return parts
    
    def _combine_units_into_chunks(
        self,
        units: List[str],
        base_metadata: Dict[str, Any]
    ) -> List[Chunk]:
        """
        Combine semantic units into chunks with overlap.
        
        Uses a sliding window approach with overlap for context preservation.
        """
        if not units:
            return []
        
        chunks = []
        current_chunk = []
        current_length = 0
        
        for i, unit in enumerate(units):
            unit_length = len(unit)
            
            # Check if adding this unit would exceed chunk size
            separator_len = 2 if current_chunk else 0  # "\n\n" separator
            
            if current_length + unit_length + separator_len > self.chunk_size:
                if current_chunk:
                    # Save current chunk
                    chunk_text = "\n\n".join(current_chunk)
                    chunks.append(Chunk(
                        content=chunk_text,
                        metadata={
                            **base_metadata,
                            "chunk_length": len(chunk_text)
                        }
                    ))
                    
                    # Calculate overlap - keep last units that fit in overlap size
                    overlap_units = []
                    overlap_length = 0
                    
                    for prev_unit in reversed(current_chunk):
                        if overlap_length + len(prev_unit) + 2 <= self.chunk_overlap:
                            overlap_units.insert(0, prev_unit)
                            overlap_length += len(prev_unit) + 2
                        else:
                            break
                    
                    current_chunk = overlap_units
                    current_length = sum(len(u) for u in current_chunk) + (len(current_chunk) - 1) * 2
            
            current_chunk.append(unit)
            current_length += unit_length + separator_len
        
        # Don't forget the last chunk
        if current_chunk:
            chunk_text = "\n\n".join(current_chunk)
            chunks.append(Chunk(
                content=chunk_text,
                metadata={
                    **base_metadata,
                    "chunk_length": len(chunk_text)
                }
            ))
        
        return chunks


class RecursiveChunker(TextChunker):
    """
    Alternative chunker using LangChain's recursive character splitter.
    
    Better for code and structured text.
    """
    
    def __init__(
        self,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None
    ):
        super().__init__(chunk_size, chunk_overlap)
        
        # Initialize LangChain splitter
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
            length_function=len
        )
    
    def chunk_text(
        self,
        text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> List[Chunk]:
        """Use LangChain splitter for chunking."""
        if not text or not text.strip():
            return []
        
        metadata = metadata or {}
        
        # Use LangChain to split
        splits = self.splitter.split_text(text)
        
        chunks = [
            Chunk(
                content=split,
                metadata={
                    **metadata,
                    "chunk_length": len(split)
                }
            )
            for split in splits
        ]
        
        logger.debug(f"Created {len(chunks)} chunks using recursive splitter")
        
        return chunks
