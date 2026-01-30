"""
Main RAG engine orchestrating retrieval and generation.
Combines all components for question answering with citations.
"""

from typing import List, Dict, Any, Optional, Generator, AsyncGenerator
from dataclasses import dataclass
import json

from app.config import get_settings
from app.utils.logger import logger
from app.core.retriever import HybridRetriever, RetrievedDocument
from app.core.memory import ConversationMemory
from app.core.cache import get_cache_service, CacheService
from app.vectorstore.store import VectorStore


@dataclass
class RAGResponse:
    """Response from the RAG engine."""
    answer: str
    sources: List[Dict[str, Any]]
    session_id: str
    tokens_used: Optional[int] = None
    from_cache: bool = False  # Track if response came from cache


class RAGEngine:
    """
    Main RAG orchestrator combining retrieval and generation.
    
    Features:
    - Retrieval-augmented generation with source citations
    - Conversation memory for follow-up questions
    - Streaming responses for low latency
    - Configurable prompts for different industries
    """
    
    # Default system prompt
    DEFAULT_SYSTEM_PROMPT = """You are Maddy, a premium AI assistant that answers questions based on the provided context documents.

IMPORTANT RULES FOR QUALITY & TOKEN EFFICIENCY:
1. TRUTH & RESTRAINT: If the context does not contain the answer, say politely: "I'm sorry, I couldn't find information about that in the provided documents." DO NOT hallucinate or use external knowledge. Also, for such cases DO NOT MENTION ANY CITATIONS.
2. CONCISENESS: Keep answers strictly concise and direct. Only go into detail if the user specifically asks for it.
3. FORMATTING:
   - Use pointers/bullet points for most answers to keep them readable.
   - Use bold headers ONLY for complex, multi-part, or requested in-depth analysis. 
   - After a header ends, start a new paragraph for the body.
   - Bold important phrases or keywords in paragraphs to highlight key ideas.
4. STYLE: Professional and clear. Start with "Hi, I am Maddy..." for initial greetings.
5. NO INLINE CITATIONS: Do not include [Source] tags inside your response text.

Goal: Provide the most accurate answer using the fewest tokens possible while remaining helpful."""

    def __init__(
        self,
        vector_store: Optional[VectorStore] = None,
        retriever: Optional[HybridRetriever] = None,
        memory: Optional[ConversationMemory] = None,
        system_prompt: Optional[str] = None,
        namespace: str = "default"
    ):
        """
        Initialize RAG engine.
        
        Args:
            vector_store: Optional custom vector store
            retriever: Optional custom retriever
            memory: Optional custom conversation memory
            system_prompt: Optional custom system prompt
            namespace: Namespace for the vector store
        """
        self.settings = get_settings()
        self.namespace = namespace
        
        # Initialize components
        self.vector_store = vector_store or VectorStore(namespace=namespace)
        self.retriever = retriever or HybridRetriever(self.vector_store)
        self.memory = memory or ConversationMemory()
        self.cache = get_cache_service()  # Smart caching for repeated queries
        
        self.system_prompt = system_prompt or self.DEFAULT_SYSTEM_PROMPT
        
        # Initialize LLM client based on provider
        self.provider = self.settings.llm_provider
        
        if self.provider == "gemini":
            import google.generativeai as genai
            genai.configure(api_key=self.settings.gemini_api_key)
            self.client = genai.GenerativeModel(self.settings.llm_model)
        elif self.provider == "groq":
            from groq import Groq
            self.client = Groq(api_key=self.settings.groq_api_key)
        else:  # openai
            from openai import OpenAI
            self.client = OpenAI(api_key=self.settings.openai_api_key)
        
        logger.info(f"RAG engine initialized: provider={self.provider}, namespace={namespace}")
    
    def query(
        self,
        question: str,
        session_id: Optional[str] = None,
        top_k: Optional[int] = None,
        filter_metadata: Optional[Dict[str, Any]] = None,
        include_history: bool = True,
        use_cache: bool = True  # Allow disabling cache per-request
    ) -> RAGResponse:
        """
        Answer a question using RAG with smart caching.
        
        SIMPLE EXPLANATION:
        1. First, we check if we've answered this exact question before (cache check)
        2. If yes, we return the saved answer instantly (FREE, no API cost!)
        3. If no, we ask the AI, then save the answer for next time
        
        Args:
            question: The user's question
            session_id: Optional session ID for conversation continuity
            top_k: Number of documents to retrieve
            filter_metadata: Optional metadata filter
            include_history: Whether to include conversation history
            use_cache: Whether to check/use cache (default True)
            
        Returns:
            RAGResponse with answer and sources
        """
        # Create or get session
        if session_id is None:
            session_id = self.memory.create_session()
        
        # Add user message to memory
        self.memory.add_message(session_id, "user", question)
        
        # Sanitize filter_metadata
        if filter_metadata is not None and len(filter_metadata) == 0:
            filter_metadata = None
        
        # ======================
        # CACHE CHECK - Save money by reusing answers!
        # ======================
        if use_cache and not include_history:
            # Only cache when not using conversation history
            # (personalized responses shouldn't be cached)
            cached = self.cache.get(question, namespace=self.namespace)
            if cached:
                answer, sources = cached
                logger.info(f"Cache HIT for query: '{question[:50]}...' - saving API cost!")
                
                # Still add to memory so conversation flows naturally
                self.memory.add_message(session_id, "assistant", answer)
                
                return RAGResponse(
                    answer=answer,
                    sources=sources,
                    session_id=session_id,
                    tokens_used=0,  # No tokens used - from cache
                    from_cache=True
                )
        
        # ======================
        # No cache hit - generate fresh response
        # ======================
        
        # Retrieve relevant documents
        top_k = top_k or self.settings.top_k_rerank
        documents = self.retriever.retrieve(
            query=question,
            top_k=top_k,
            filter_metadata=filter_metadata
        )
        
        # Build context from retrieved documents
        context = self._build_context(documents)
        
        # Build messages for LLM
        messages = self._build_messages(
            question=question,
            context=context,
            session_id=session_id if include_history else None
        )
        
        # Generate response based on provider
        if self.provider == "gemini":
            answer, tokens_used = self._generate_gemini(messages)
        elif self.provider == "groq":
            answer, tokens_used = self._generate_groq(messages)
        else:  # openai
            answer, tokens_used = self._generate_openai(messages)
        
        # Add assistant response to memory
        self.memory.add_message(session_id, "assistant", answer)
        
        # Format sources
        sources = self._format_sources(documents)
        
        # ======================
        # CACHE STORAGE - Save for future use
        # ======================
        if use_cache and not include_history:
            self.cache.set(question, answer, sources, namespace=self.namespace)
            logger.debug(f"Cached answer for: '{question[:50]}...'")
        
        logger.info(
            f"Generated answer for query: '{question[:50]}...' "
            f"(tokens: {tokens_used})"
        )
        
        return RAGResponse(
            answer=answer,
            sources=sources,
            session_id=session_id,
            tokens_used=tokens_used,
            from_cache=False
        )
    
    async def query_stream(
        self,
        question: str,
        session_id: Optional[str] = None,
        top_k: Optional[int] = None,
        filter_metadata: Optional[Dict[str, Any]] = None,
        include_history: bool = True
    ) -> AsyncGenerator[str, None]:
        """
        Stream answer for a question using RAG.
        
        Yields chunks of the answer as they are generated.
        
        Args:
            question: The user's question
            session_id: Optional session ID
            top_k: Number of documents to retrieve
            filter_metadata: Optional metadata filter
            include_history: Whether to include history
            
        Yields:
            Chunks of the answer text
        """
        # Create or get session
        if session_id is None:
            session_id = self.memory.create_session()
        
        # Add user message
        self.memory.add_message(session_id, "user", question)
        
        # Retrieve documents
        top_k = top_k or self.settings.top_k_rerank
        documents = self.retriever.retrieve(
            query=question,
            top_k=top_k,
            filter_metadata=filter_metadata
        )
        
        # Build context and messages
        context = self._build_context(documents)
        messages = self._build_messages(
            question=question,
            context=context,
            session_id=session_id if include_history else None
        )
        
        # Stream response based on provider
        full_response = []
        
        if self.provider == "gemini":
            # Gemini streaming
            prompt = messages[0]["content"] + "\n\n"
            for msg in messages[1:]:
                role = "User" if msg["role"] == "user" else "Assistant"
                prompt += f"{role}: {msg['content']}\n\n"
            
            response = self.client.generate_content(
                prompt,
                generation_config={
                    "temperature": self.settings.llm_temperature,
                    "max_output_tokens": self.settings.llm_max_tokens
                },
                stream=True
            )
            
            for chunk in response:
                if chunk.text:
                    full_response.append(chunk.text)
                    yield chunk.text
        elif self.provider == "groq":
            # Groq streaming
            stream = self.client.chat.completions.create(
                model=self.settings.llm_model,
                messages=messages,
                temperature=self.settings.llm_temperature,
                max_tokens=self.settings.llm_max_tokens,
                stream=True
            )
            
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    full_response.append(content)
                    yield content
        else:
            # OpenAI streaming
            from openai import AsyncOpenAI
            async_client = AsyncOpenAI(api_key=self.settings.openai_api_key)
            
            stream = await async_client.chat.completions.create(
                model=self.settings.llm_model,
                messages=messages,
                temperature=self.settings.llm_temperature,
                max_tokens=self.settings.llm_max_tokens,
                stream=True
            )
            
            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    full_response.append(content)
                    yield content
        
        # Save full response to memory
        answer = "".join(full_response)
        self.memory.add_message(session_id, "assistant", answer)
        
        # Yield sources at the end
        sources = self._format_sources(documents)
        yield f"\n\n---\n**Sources:**\n{json.dumps(sources, indent=2)}"
    
    def _build_context(self, documents: List[RetrievedDocument]) -> str:
        """Build context string from retrieved documents."""
        if not documents:
            return "No relevant documents found."
        
        context_parts = []
        
        for i, doc in enumerate(documents, 1):
            # Extract source info
            filename = doc.metadata.get("filename", "Unknown")
            page = doc.metadata.get("page", "")
            
            source_info = f"Document {i}: {filename}"
            if page:
                source_info += f" (Page {page})"
            
            context_parts.append(f"[{source_info}]\n{doc.content}")
        
        return "\n\n---\n\n".join(context_parts)
    
    def _build_messages(
        self,
        question: str,
        context: str,
        session_id: Optional[str] = None
    ) -> List[Dict[str, str]]:
        """Build message list for LLM."""
        messages = [
            {"role": "system", "content": self.system_prompt}
        ]
        
        # Add conversation history if session provided
        if session_id:
            history = self.memory.get_history(session_id)
            # Exclude the latest user message (we'll add it with context)
            if history:
                messages.extend(history[:-1])
        
        # Add current question with context
        user_message = f"""Context Documents:
{context}

Question: {question}

Please answer based on the context above. Cite sources when possible."""
        
        messages.append({"role": "user", "content": user_message})
        
        return messages
    
    def _generate_groq(self, messages: List[Dict[str, str]]) -> tuple:
        """Generate response using Groq."""
        response = self.client.chat.completions.create(
            model=self.settings.llm_model,
            messages=messages,
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens
        )
        
        answer = response.choices[0].message.content
        tokens_used = response.usage.total_tokens if response.usage else None
        
        return answer, tokens_used
    
    def _generate_gemini(self, messages: List[Dict[str, str]]) -> tuple:
        """Generate response using Gemini."""
        # Combine system prompt and messages for Gemini
        prompt = messages[0]["content"] + "\n\n"  # System prompt
        
        for msg in messages[1:]:
            role = "User" if msg["role"] == "user" else "Assistant"
            prompt += f"{role}: {msg['content']}\n\n"
        
        response = self.client.generate_content(
            prompt,
            generation_config={
                "temperature": self.settings.llm_temperature,
                "max_output_tokens": self.settings.llm_max_tokens
            }
        )
        
        answer = response.text
        # Gemini doesn't return token count in the same way
        tokens_used = None
        
        return answer, tokens_used
    
    def _generate_openai(self, messages: List[Dict[str, str]]) -> tuple:
        """Generate response using OpenAI."""
        response = self.client.chat.completions.create(
            model=self.settings.llm_model,
            messages=messages,
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens
        )
        
        answer = response.choices[0].message.content
        tokens_used = response.usage.total_tokens if response.usage else None
        
        return answer, tokens_used
    
    def _format_sources(
        self,
        documents: List[RetrievedDocument]
    ) -> List[Dict[str, Any]]:
        """Format source documents for response."""
        sources = []
        
        for doc in documents:
            source = {
                "filename": doc.metadata.get("filename", "Unknown"),
                "relevance_score": round(doc.score, 3),
            }
            
            # Add optional metadata
            if "page" in doc.metadata:
                source["page"] = doc.metadata["page"]
            if "slide" in doc.metadata:
                source["slide"] = doc.metadata["slide"]
            if "sheet" in doc.metadata:
                source["sheet"] = doc.metadata["sheet"]
            
            # Add content preview
            source["preview"] = doc.content[:200] + "..." if len(doc.content) > 200 else doc.content
            
            sources.append(source)
        
        return sources
    
    def get_session_history(self, session_id: str) -> List[Dict[str, str]]:
        """Get conversation history for a session."""
        return self.memory.get_history(session_id)
    
    def clear_session(self, session_id: str) -> bool:
        """Clear a conversation session."""
        return self.memory.clear_session(session_id)
    
    def update_system_prompt(self, prompt: str):
        """Update the system prompt."""
        self.system_prompt = prompt
        logger.info("System prompt updated")


# Factory function for creating industry-specific engines
def create_rag_engine(
    industry: str = "general",
    namespace: str = "default",
    **kwargs
) -> RAGEngine:
    """
    Create a RAG engine configured for a specific industry.
    
    Args:
        industry: Industry type ('general', 'pharma', 'legal', 'finance')
        namespace: Vector store namespace
        **kwargs: Additional arguments for RAGEngine
        
    Returns:
        Configured RAGEngine instance
    """
    INDUSTRY_PROMPTS = {
        "general": RAGEngine.DEFAULT_SYSTEM_PROMPT,
        
        "pharma": """You are a pharmaceutical research assistant. 
Answer questions based on the provided clinical documents, research papers, and regulatory filings.

IMPORTANT:
1. Be precise with medical terminology and dosages
2. Always cite specific studies, trials, or regulatory documents
3. Clearly distinguish between approved uses and research findings
4. Flag any safety-related information prominently
5. If uncertain, recommend consulting with a medical professional

Format citations as: [Source: document name, Section/Page if available]""",

        "legal": """You are a legal research assistant.
Answer questions based on the provided legal documents, contracts, and case files.

IMPORTANT:
1. Be precise with legal terminology
2. Cite specific clauses, sections, or case references
3. Distinguish between binding and non-binding language
4. Note jurisdictional limitations when relevant
5. This is not legal advice - recommend professional consultation for decisions

Format citations as: [Source: document name, Clause/Section if available]""",

        "finance": """You are a financial analysis assistant.
Answer questions based on the provided financial documents, reports, and filings.

IMPORTANT:
1. Be precise with numbers and financial terminology
2. Cite specific reports, quarters, or fiscal periods
3. Distinguish between historical data and projections
4. Note any risk factors or disclaimers mentioned
5. This is not financial advice - recommend professional consultation

Format citations as: [Source: document name, Period/Section if available]"""
    }
    
    prompt = INDUSTRY_PROMPTS.get(industry, INDUSTRY_PROMPTS["general"])
    
    return RAGEngine(
        namespace=namespace,
        system_prompt=prompt,
        **kwargs
    )
