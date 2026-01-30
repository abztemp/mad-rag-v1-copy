"""
Vector store module using ChromaDB.
Provides document storage, retrieval, and management with namespace isolation.
"""

from typing import List, Optional, Dict, Any, Tuple
from pathlib import Path
import uuid
import json

from app.config import get_settings
from app.utils.logger import logger
from app.vectorstore.embeddings import EmbeddingGenerator
from app.processing.chunker import Chunk


class VectorStore:
    """
    ChromaDB-based vector store with tenant/namespace isolation.
    
    Features:
    - Persistent storage
    - Namespace isolation for multi-tenancy
    - Metadata filtering
    - Batch operations for efficiency
    """
    
    def __init__(
        self,
        namespace: Optional[str] = None,
        persist_directory: Optional[str] = None,
        embedding_generator: Optional[EmbeddingGenerator] = None
    ):
        """
        Initialize vector store.
        
        Args:
            namespace: Collection namespace for tenant isolation
            persist_directory: Path for persistent storage
            embedding_generator: Optional custom embedding generator
        """
        import chromadb
        from chromadb.config import Settings as ChromaSettings
        
        settings = get_settings()
        
        self.namespace = namespace or settings.default_collection
        persist_dir = persist_directory or settings.vectordb_path
        
        # Ensure directory exists
        Path(persist_dir).mkdir(parents=True, exist_ok=True)
        
        # Initialize ChromaDB with persistence
        self.client = chromadb.PersistentClient(
            path=persist_dir,
            settings=ChromaSettings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        
        # Initialize embedding generator
        self.embedding_generator = embedding_generator or EmbeddingGenerator()
        
        # Get or create collection
        self.collection = self.client.get_or_create_collection(
            name=self.namespace,
            metadata={"hnsw:space": "cosine"}  # Use cosine similarity
        )
        
        logger.info(
            f"Vector store initialized: namespace='{self.namespace}', "
            f"documents={self.collection.count()}"
        )
    
    def add_chunks(
        self,
        chunks: List[Chunk],
        batch_size: int = 100
    ) -> List[str]:
        """
        Add chunks to the vector store.
        
        Args:
            chunks: List of Chunk objects to add
            batch_size: Number of chunks to process at once
            
        Returns:
            List of generated chunk IDs
        """
        if not chunks:
            return []
        
        all_ids = []
        
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            
            # Prepare data
            ids = [
                chunk.chunk_id or f"chunk_{uuid.uuid4().hex[:8]}"
                for chunk in batch
            ]
            
            texts = [chunk.content for chunk in batch]
            
            # Generate embeddings
            embeddings = self.embedding_generator.embed_texts(texts)
            
            # Prepare metadata (ChromaDB requires simple types)
            metadatas = [
                self._sanitize_metadata(chunk.metadata)
                for chunk in batch
            ]
            
            # Add to collection
            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metadatas
            )
            
            all_ids.extend(ids)
            logger.debug(f"Added batch {i//batch_size + 1}: {len(batch)} chunks")
        
        logger.info(f"Added {len(all_ids)} chunks to collection '{self.namespace}'")
        
        return all_ids
    
    def search(
        self,
        query: str,
        top_k: int = 5,
        filter_metadata: Optional[Dict[str, Any]] = None,
        include_embeddings: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Search for similar documents.
        
        Args:
            query: Search query text
            top_k: Number of results to return
            filter_metadata: Optional metadata filter
            include_embeddings: Whether to include embedding vectors
            
        Returns:
            List of results with content, metadata, and similarity score
        """
        # Sanitize filter_metadata
        if filter_metadata is not None and len(filter_metadata) == 0:
            filter_metadata = None
        
        # Generate query embedding
        query_embedding = self.embedding_generator.embed_text(query)
        
        # Build query parameters
        query_params = {
            "query_embeddings": [query_embedding],
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"]
        }
        
        if include_embeddings:
            query_params["include"].append("embeddings")
        
        if filter_metadata is not None:
            where_clause = self._build_where_clause(filter_metadata)
            if where_clause is not None:
                query_params["where"] = where_clause
        
        # Execute query
        results = self.collection.query(**query_params)
        
        # Format results
        formatted = []
        
        for i in range(len(results["ids"][0])):
            result = {
                "id": results["ids"][0][i],
                "content": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                # Convert distance to similarity (cosine distance to similarity)
                "similarity": 1 - results["distances"][0][i]
            }
            
            if include_embeddings and "embeddings" in results:
                result["embedding"] = results["embeddings"][0][i]
            
            formatted.append(result)
        
        logger.debug(f"Search returned {len(formatted)} results")
        
        return formatted
    
    def search_with_score_threshold(
        self,
        query: str,
        top_k: int = 5,
        score_threshold: float = 0.5,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search with a minimum similarity score threshold.
        
        Args:
            query: Search query text
            top_k: Maximum number of results
            score_threshold: Minimum similarity score (0-1)
            filter_metadata: Optional metadata filter
            
        Returns:
            Filtered list of results meeting threshold
        """
        results = self.search(query, top_k, filter_metadata)
        
        filtered = [r for r in results if r["similarity"] >= score_threshold]
        
        logger.debug(
            f"Score threshold ({score_threshold}) filtered: "
            f"{len(results)} -> {len(filtered)} results"
        )
        
        return filtered
    
    def delete_by_metadata(self, filter_metadata: Dict[str, Any]) -> int:
        """
        Delete documents matching metadata filter.
        
        Args:
            filter_metadata: Metadata filter for deletion
            
        Returns:
            Number of documents deleted
        """
        # Sanitize filter_metadata
        if filter_metadata is not None and len(filter_metadata) == 0:
            filter_metadata = None
        
        if not filter_metadata:
            logger.warning("No filter provided for delete_by_metadata")
            return 0
        
        where_clause = self._build_where_clause(filter_metadata)
        
        if where_clause is None:
            logger.warning("No valid filter provided for delete_by_metadata")
            return 0
        
        # Get matching IDs first
        results = self.collection.get(
            where=where_clause,
            include=["metadatas"]
        )
        
        if not results["ids"]:
            return 0
        
        count = len(results["ids"])
        self.collection.delete(ids=results["ids"])
        
        logger.info(f"Deleted {count} documents matching filter: {filter_metadata}")
        
        return count
    
    def delete_by_ids(self, ids: List[str]) -> int:
        """
        Delete documents by their IDs.
        
        Args:
            ids: List of document IDs to delete
            
        Returns:
            Number of documents deleted
        """
        if not ids:
            return 0
        
        self.collection.delete(ids=ids)
        logger.info(f"Deleted {len(ids)} documents by ID")
        
        return len(ids)
    
    def get_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a single document by ID.
        
        Args:
            doc_id: Document ID
            
        Returns:
            Document data or None if not found
        """
        results = self.collection.get(
            ids=[doc_id],
            include=["documents", "metadatas"]
        )
        
        if not results["ids"]:
            return None
        
        return {
            "id": results["ids"][0],
            "content": results["documents"][0],
            "metadata": results["metadatas"][0]
        }
    
    def list_documents(
        self,
        limit: int = 100,
        offset: int = 0,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        List documents in the collection.
        
        Args:
            limit: Maximum number of documents
            offset: Offset for pagination
            filter_metadata: Optional metadata filter
            
        Returns:
            List of document summaries
        """
        # Sanitize filter_metadata
        if filter_metadata is not None and len(filter_metadata) == 0:
            filter_metadata = None
        
        query_params = {
            "include": ["metadatas"],
            "limit": limit,
            "offset": offset
        }
        
        if filter_metadata is not None:
            where_clause = self._build_where_clause(filter_metadata)
            if where_clause is not None:
                query_params["where"] = where_clause
        
        results = self.collection.get(**query_params)
        
        documents = []
        for i, doc_id in enumerate(results["ids"]):
            documents.append({
                "id": doc_id,
                "metadata": results["metadatas"][i]
            })
        
        return documents
    
    def count(self, filter_metadata: Optional[Dict[str, Any]] = None) -> int:
        """
        Count documents in the collection.
        
        Args:
            filter_metadata: Optional metadata filter
            
        Returns:
            Number of documents
        """
        # Sanitize filter_metadata
        if filter_metadata is not None and len(filter_metadata) == 0:
            filter_metadata = None
        
        if filter_metadata is not None:
            where_clause = self._build_where_clause(filter_metadata)
            if where_clause is not None:
                results = self.collection.get(
                    where=where_clause,
                    include=[]
                )
                return len(results["ids"])
        
        return self.collection.count()
    
    def clear(self):
        """Clear all documents from the collection."""
        self.client.delete_collection(self.namespace)
        self.collection = self.client.create_collection(
            name=self.namespace,
            metadata={"hnsw:space": "cosine"}
        )
        logger.warning(f"Cleared all documents from collection '{self.namespace}'")
    
    def _sanitize_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sanitize metadata for ChromaDB (only str, int, float, bool allowed).
        """
        sanitized = {}
        
        for key, value in metadata.items():
            if isinstance(value, (str, int, float, bool)):
                sanitized[key] = value
            elif isinstance(value, list):
                # Convert lists to JSON strings
                sanitized[key] = json.dumps(value)
            elif value is None:
                sanitized[key] = ""
            else:
                sanitized[key] = str(value)
        
        return sanitized
    
    def _build_where_clause(
        self,
        filter_metadata: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Build ChromaDB where clause from filter dict."""
        # Handle empty or None filter
        if not filter_metadata or len(filter_metadata) == 0:
            return None
        
        if len(filter_metadata) == 1:
            key, value = list(filter_metadata.items())[0]
            return {key: {"$eq": value}}
        
        # Multiple conditions use $and
        conditions = [
            {key: {"$eq": value}}
            for key, value in filter_metadata.items()
        ]
        
        if not conditions:
            return None
        
        return {"$and": conditions}
