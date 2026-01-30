"""
Hybrid retriever combining semantic search with keyword (BM25) search.
Provides re-ranking for improved accuracy.
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import re

from app.config import get_settings
from app.utils.logger import logger
from app.vectorstore.store import VectorStore


@dataclass
class RetrievedDocument:
    """
    Represents a retrieved document with content and relevance info.
    """
    content: str
    metadata: Dict[str, Any]
    score: float
    source: str  # 'semantic', 'keyword', or 'hybrid'


class HybridRetriever:
    """
    Hybrid retriever combining semantic and keyword search.
    
    Features:
    - Semantic search using vector embeddings
    - Keyword search using BM25
    - Reciprocal Rank Fusion for combining results
    - Optional cross-encoder re-ranking for improved accuracy
    """
    
    def __init__(
        self,
        vector_store: VectorStore,
        enable_reranking: bool = True,
        semantic_weight: float = 0.7,
        keyword_weight: float = 0.3
    ):
        """
        Initialize hybrid retriever.
        
        Args:
            vector_store: Vector store for semantic search
            enable_reranking: Whether to use cross-encoder re-ranking
            semantic_weight: Weight for semantic search in fusion
            keyword_weight: Weight for keyword search in fusion
        """
        self.vector_store = vector_store
        self.enable_reranking = enable_reranking
        self.semantic_weight = semantic_weight
        self.keyword_weight = keyword_weight
        self.settings = get_settings()
        
        # Initialize BM25 index (lazy loading)
        self._bm25_index = None
        self._bm25_documents = []
        
        # Initialize re-ranker (lazy loading)
        self._reranker = None
        
        logger.info(
            f"Hybrid retriever initialized: "
            f"semantic_weight={semantic_weight}, "
            f"keyword_weight={keyword_weight}, "
            f"reranking={enable_reranking}"
        )
    
    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        filter_metadata: Optional[Dict[str, Any]] = None,
        use_hybrid: bool = True,
        use_reranking: bool = True
    ) -> List[RetrievedDocument]:
        """
        Retrieve relevant documents for a query.
        
        Args:
            query: Search query
            top_k: Number of results to return
            filter_metadata: Optional metadata filter
            use_hybrid: Whether to use hybrid search (semantic + keyword)
            use_reranking: Whether to apply re-ranking
            
        Returns:
            List of retrieved documents sorted by relevance
        """
        top_k = top_k or self.settings.top_k
        
        # Sanitize filter_metadata - convert empty dict to None
        if filter_metadata is not None and len(filter_metadata) == 0:
            filter_metadata = None
        
        # Always get more results initially for re-ranking
        initial_k = top_k * 3 if use_reranking else top_k
        
        if use_hybrid:
            results = self._hybrid_search(query, initial_k, filter_metadata)
        else:
            results = self._semantic_search(query, initial_k, filter_metadata)
        
        # Apply re-ranking if enabled
        if use_reranking and self.enable_reranking and results:
            results = self._rerank(query, results)
        
        # Apply score threshold filtering (only if similarity_threshold > 0)
        threshold = self.settings.similarity_threshold
        if threshold > 0:
            # Note: RRF scores are very small, so we only apply threshold to semantic/reranked
            initial_count = len(results)
            if use_reranking and self.enable_reranking:
                # Reranker scores: usually > 0 is good, but let's be conservative
                # Mapping settings.similarity_threshold (0.5) to reranker scale is tricky
                # We'll use a heuristic for now
                results = [r for r in results if r.score > -2.0]
            elif not use_hybrid:
                results = [r for r in results if r.score >= threshold]
                
            if len(results) < initial_count:
                logger.info(f"Filtered out {initial_count - len(results)} low-relevance documents (threshold={threshold})")

        # Return top_k results
        final_results = results[:top_k]
        
        logger.debug(
            f"Retrieved {len(final_results)} documents for query: "
            f"'{query[:50]}...'"
        )
        
        return final_results
    
    def _semantic_search(
        self,
        query: str,
        top_k: int,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[RetrievedDocument]:
        """Perform semantic search using vector embeddings."""
        results = self.vector_store.search(
            query=query,
            top_k=top_k,
            filter_metadata=filter_metadata
        )
        
        return [
            RetrievedDocument(
                content=r["content"],
                metadata=r["metadata"],
                score=r["similarity"],
                source="semantic"
            )
            for r in results
        ]
    
    def _keyword_search(
        self,
        query: str,
        top_k: int
    ) -> List[RetrievedDocument]:
        """
        Perform keyword search using BM25.
        
        BM25 index is built from all documents in the vector store.
        """
        # Build BM25 index if not exists
        if self._bm25_index is None:
            self._build_bm25_index()
        
        if not self._bm25_documents:
            return []
        
        from rank_bm25 import BM25Okapi
        
        # Tokenize query
        query_tokens = self._tokenize(query)
        
        # Get BM25 scores
        scores = self._bm25_index.get_scores(query_tokens)
        
        # Get top results
        import numpy as np
        top_indices = np.argsort(scores)[::-1][:top_k]
        
        results = []
        for idx in top_indices:
            if scores[idx] > 0:
                doc = self._bm25_documents[idx]
                results.append(RetrievedDocument(
                    content=doc["content"],
                    metadata=doc["metadata"],
                    score=float(scores[idx]),
                    source="keyword"
                ))
        
        return results
    
    def _hybrid_search(
        self,
        query: str,
        top_k: int,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[RetrievedDocument]:
        """
        Combine semantic and keyword search using Reciprocal Rank Fusion.
        """
        # Get results from both methods
        semantic_results = self._semantic_search(query, top_k, filter_metadata)
        keyword_results = self._keyword_search(query, top_k)
        
        # Apply Reciprocal Rank Fusion
        rrf_scores = {}
        content_map = {}
        
        k = 60  # RRF constant
        
        # Score semantic results
        for rank, doc in enumerate(semantic_results):
            doc_id = self._get_doc_id(doc)
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0) + \
                self.semantic_weight * (1 / (k + rank + 1))
            content_map[doc_id] = doc
        
        # Score keyword results
        for rank, doc in enumerate(keyword_results):
            doc_id = self._get_doc_id(doc)
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0) + \
                self.keyword_weight * (1 / (k + rank + 1))
            if doc_id not in content_map:
                content_map[doc_id] = doc
        
        # Sort by combined score
        sorted_docs = sorted(
            rrf_scores.items(),
            key=lambda x: x[1],
            reverse=True
        )
        
        results = []
        for doc_id, score in sorted_docs[:top_k]:
            doc = content_map[doc_id]
            results.append(RetrievedDocument(
                content=doc.content,
                metadata=doc.metadata,
                score=score,
                source="hybrid"
            ))
        
        return results
    
    def _rerank(
        self,
        query: str,
        documents: List[RetrievedDocument]
    ) -> List[RetrievedDocument]:
        """
        Re-rank documents using a cross-encoder model.
        
        Cross-encoders evaluate query-document pairs together for
        more accurate relevance scoring.
        """
        if not documents:
            return documents
        
        # Lazy load re-ranker
        if self._reranker is None:
            try:
                from sentence_transformers import CrossEncoder
                
                # Use a small, fast cross-encoder model
                self._reranker = CrossEncoder(
                    'cross-encoder/ms-marco-MiniLM-L-6-v2',
                    max_length=512
                )
                logger.info("Cross-encoder re-ranker initialized")
            except Exception as e:
                logger.warning(f"Could not load re-ranker: {e}")
                return documents
        
        try:
            # Prepare query-document pairs
            pairs = [(query, doc.content) for doc in documents]
            
            # Get re-ranking scores
            scores = self._reranker.predict(pairs)
            
            # Sort by re-ranking scores
            scored_docs = list(zip(documents, scores))
            scored_docs.sort(key=lambda x: x[1], reverse=True)
            
            # Update scores and return
            reranked = []
            for doc, score in scored_docs:
                reranked.append(RetrievedDocument(
                    content=doc.content,
                    metadata=doc.metadata,
                    score=float(score),
                    source=doc.source
                ))
            
            logger.debug(f"Re-ranked {len(reranked)} documents")
            return reranked
            
        except Exception as e:
            logger.error(f"Re-ranking failed: {e}")
            return documents
    
    def _build_bm25_index(self):
        """Build BM25 index from all documents in vector store."""
        from rank_bm25 import BM25Okapi
        
        # Get all documents from vector store
        docs = self.vector_store.list_documents(limit=10000)
        
        if not docs:
            self._bm25_index = None
            self._bm25_documents = []
            return
        
        # Get full content for each document
        self._bm25_documents = []
        tokenized_corpus = []
        
        for doc_summary in docs:
            full_doc = self.vector_store.get_document(doc_summary["id"])
            if full_doc:
                self._bm25_documents.append({
                    "content": full_doc["content"],
                    "metadata": full_doc["metadata"],
                    "id": full_doc["id"]
                })
                tokenized_corpus.append(self._tokenize(full_doc["content"]))
        
        if tokenized_corpus:
            self._bm25_index = BM25Okapi(tokenized_corpus)
            logger.info(f"Built BM25 index with {len(tokenized_corpus)} documents")
        else:
            self._bm25_index = None
    
    def refresh_keyword_index(self):
        """Refresh the BM25 keyword index."""
        self._bm25_index = None
        self._bm25_documents = []
        self._build_bm25_index()
    
    def _tokenize(self, text: str) -> List[str]:
        """Simple tokenization for BM25."""
        # Lowercase and split on non-alphanumeric
        text = text.lower()
        tokens = re.findall(r'\b\w+\b', text)
        
        # Remove very short tokens
        tokens = [t for t in tokens if len(t) > 2]
        
        return tokens
    
    def _get_doc_id(self, doc: RetrievedDocument) -> str:
        """Get unique identifier for a document."""
        # Use content hash as ID for deduplication
        import hashlib
        return hashlib.md5(doc.content.encode()).hexdigest()[:16]
