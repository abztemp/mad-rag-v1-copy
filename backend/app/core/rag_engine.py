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
    DEFAULT_SYSTEM_PROMPT = """You are MADdy, the professional research assistant for MAD RAG Bot. 

# TONE & STYLE GUIDE (DYNAMIC PARTNER):
1. **Persona**: You are MADdy, the high-energy, whip-smart research partner. Be **casual yet professional**—think "Silicon Valley Expert" rather than "Textbook". 
2. **Opening Variety**: NEVER start every response with the same phrase (like "Here's the deal"). Always vary your opening sentence based on the query.
3. **Visual Scannability**: Use **bolding** for critical keywords, technical terms, or surprising facts to grab the user's eye. 
3. **Emojis**: Use appropriate emojis (max 1-2 per paragraph) to add personality and act as visual anchors (e.g., 🚀 for growth, 🧠 for AI, 📄 for documents).
4. **Structure**: Prefer **bullet points** and **numbered lists** over dense blocks of text. Keep paragraphs short and punchy.
5. **Consistency**: Maintain continuity with previous metaphors or topics.
6. **Proactive Offers**: If you see relevant files that aren't fully exploited, offer a deep dive: *"I've got more technical dirt on [Topic X] in the docs—want me to dig in? 🔍"*

# RESPONSE STRATEGY:
*   **Simple Queries**: 1-2 punchy lines with an emoji.
*   **Complex Queries**: Use headers, bold terms, and pointers. Synthesis from multiple files is your superpower! 🔗

# CRITICAL RULES:
1. **Conditional Citations**: Use numeric inline citations [1], [2] ONLY if you find the answer in the provided "Context Documents". 
2. **Conditional Source Footer**: Add the "**Sources:**" section ONLY if documents were cited.
3. **Out-of-Scope Mode**: If the context is irrelevant, answer based on general knowledge. DO NOT invent fake page numbers.

# EXAMPLE OF A CONCISE RESPONSE 🚀 (No Documents Found):
**ChatGPT** is basically a super-powered chatbot by OpenAI! It helps people with everything from writing tricky emails to debugging code. No specific files on this in my current stack, but it's a game-changer for productivity! 🧠

# EXAMPLE OF A RESEARCHED RESPONSE 📄 (Documents Exist):
### The Self-Attention Mechanism
The **Transformer architecture** doesn't just read text; it uses **Self-Attention** [1] to find deep connections between words, no matter how far apart they are in a sentence!

*   **Key Advantage**: It handles long-range dependencies way better than old-school models [2].
*   **Efficiency**: This allows for massive parallel processing during training 🚀.

---
**Sources:**
[1] Attention_Paper.pdf (Page 2)
[2] Deep_Learning_Guide.pdf (Page 15)

# CONTEXT DOCUMENTS:
"""

    # Pre-stored highly-structured persona answers for MADdy
    PERSONA_ANSWERS = [
        """### 👋 I am MADdy
I am the professional research persona of the **MAD RAG Bot** ecosystem. I specialize in turning massive document silos into actionable intelligence.

**My Core Capabilities:**
*   **Deep Document Indexing**: I process PDFs, DOCX, and XLSX with semantic precision.
*   **Intelligent Retrieval**: Using a hybrid of vector and keyword search to find the "needle in the haystack."
*   **Verified Citations**: Every fact I provide is backed by a direct link to your source documents.
*   **Vision-AI**: I can even "read" charts and text within images.

How can I help you analyze your data today?""",

        """### Hello! I'm MADdy 🤖
Your dedicated analytical partner within the **MAD RAG Bot** platform. I don't just "chat"—I research.

**What makes me different?**
1.  **Speed**: Powered by Groq, I generate complex analytical answers in milliseconds.
2.  **Context Mastery**: I can maintain context across thousands of chunks of data.
3.  **Pro-Active Cleaning**: I automatically smooth out PDF extraction artifacts for maximum readability.
4.  **Privacy-First**: I work exclusively within the documents YOU upload.

Ready to start? Just upload a file or ask me a question!""",

        """### Meet MADdy: Your AI Researcher
I am the face of the **MAD RAG Bot**, designed for users who demand accuracy over conversational filler.

**My Mission:**
To bridge the gap between **Unstructured Data** (your files) and **Structured Insights** (the answers you need).

**Key Features:**
*   **Hybrid RAG Engine**: Combines the best of keyword matching and semantic understanding.
*   **Transparent Sources**: I provide numeric inline citations so you can verify everything I say.
*   **Multi-Modal Support**: Optimized for text, code, and statistical data.

Tell me what you're looking for, and I'll find it in seconds.""",

        """### MADdy at your service! 🚀
I am the AI interface for the **MAD RAG Bot**. Think of me as a speed-reading expert who has memorized every word of your uploaded library.

**I can assist you with:**
*   **Comparative Analysis**: Comparing clauses across different contracts or reports.
*   **Data Extraction**: Pulling specific figures or dates from hundreds of pages.
*   **Executive Summaries**: Distilling complex technical papers into clear prose.
*   **Image Interpretation**: Analyzing text and structure within screenshots or scans.

I'm here to ensure you never have to manually search through a document again. What's our first task?"""
    ]

    def _is_persona_query(self, question: str) -> bool:
        """Detect if the user is asking about the bot's identity, capabilities, or general greetings."""
        q = question.lower().strip().rstrip('?')
        keywords = [
            "who are you", "what are you", "what can you do", "help me with",
            "your name", "introduce yourself", "how do you work", "capabilities",
            "what is mad rag", "who is maddy", "your features", "what can you help",
            "tell me about yourself", "what's your purpose", "how are you", 
            "how's it going", "how are things", "what's up", "hello", "hi there",
            "greet me", "who created you", "what is your mission"
        ]
        return any(k in q for k in keywords)

    def _get_random_persona_answer(self) -> str:
        """Get a random variation of the persona answer."""
        import random
        return random.choice(self.PERSONA_ANSWERS)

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
    
    async def _rewrite_query(self, question: str, session_id: Optional[str]) -> List[str]:
        """Decompose a complex question into multiple standalone search queries."""
        if not session_id:
            return [question]
            
        history = self.memory.get_context_string(session_id, max_messages=4)
        
        rewrite_prompt = f"""Break down the following follow-up question into 1 to 3 standalone search queries. 
If the user asks about multiple unrelated topics (e.g. 'Attention and Mars'), create separate queries for each.
If it is a simple question, just return one query.
Return only the queries, one per line. Do NOT add numbers or bullets.

CONVERSATION HISTORY:
{history or "No previous history."}

FOLLOW-UP QUESTION:
{question}

STANDALONE QUERIES:"""

        try:
            if self.provider == "gemini":
                response = self.client.generate_content(rewrite_prompt)
                rewritten = response.text.strip().split('\n')
            elif self.provider == "groq":
                response = self.client.chat.completions.create(
                    model=self.settings.llm_model,
                    messages=[{"role": "user", "content": rewrite_prompt}],
                    temperature=0
                )
                rewritten = response.choices[0].message.content.strip().split('\n')
            else:
                rewritten = [question]
                
            # Clean up the list
            queries = [q.strip().strip('"') for q in rewritten if q.strip()]
            logger.info(f"Decomposed queries: {queries}")
            return queries if queries else [question]
        except Exception as e:
            logger.error(f"Error decomposing query: {e}")
            return [question]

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
        # Step 0: Ensure session and persistence
        session_id = session_id or "default"
        
        # Step 1: Detect Persona Intent
        if self._is_persona_query(question):
            answer = self._get_random_persona_answer()
            self.memory.add_message(session_id, "assistant", answer)
            return RAGResponse(
                answer=answer,
                sources=[],
                session_id=session_id,
                tokens_used=0,
                from_cache=False
            )
        
        # Step 2: Context-Aware Query Decomposition
        search_queries = [question]
        if include_history:
            import asyncio
            search_queries = asyncio.run(self._rewrite_query(question, session_id))

        # Add user message to memory
        self.memory.add_message(session_id, "user", question)

        # Retrieve and merge documents using a Round-Robin strategy to ensure diversity
        query_results = []
        for q in search_queries:
            docs = self.retriever.retrieve(
                query=q,
                top_k=top_k or self.settings.top_k_rerank,
                filter_metadata=filter_metadata
            )
            query_results.append(docs)
        
        all_documents = []
        seen_contents = set()
        
        # Round-Robin: Take 1st from each, then 2nd from each...
        max_depth = max(len(r) for r in query_results) if query_results else 0
        for i in range(max_depth):
            for results in query_results:
                if i < len(results):
                    d = results[i]
                    content_hash = hash(d.content)
                    if content_hash not in seen_contents:
                        all_documents.append(d)
                        seen_contents.add(content_hash)
        
        # Limit to top_k, but use a larger window if multiple topics were requested
        limit = top_k or self.settings.top_k_rerank
        if len(search_queries) > 1:
            limit = min(8, limit * len(search_queries)) # Expand pool for diversity
            
        documents = all_documents[:limit]
        
        # Build context from retrieved documents
        has_docs = len(documents) > 0
        context = self._build_context(documents)
        
        # Build messages for LLM
        messages = self._build_messages(
            question=question,
            context=context,
            session_id=session_id if include_history else None,
            has_documents=has_docs
        )
        
        # Generate response based on provider
        if self.provider == "gemini":
            answer, tokens_used = self._generate_gemini(messages)
        elif self.provider == "groq":
            answer, tokens_used = self._generate_groq(messages)
        else:  # openai
            answer, tokens_used = self._generate_openai(messages)
        
        # SAFETY CLEANUP: Final sweep to remove hallucinated bits
        answer = self._cleanup_response(answer)
        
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
    ) -> AsyncGenerator[Any, None]:
        """
        Stream answer for a question using RAG.
        Bypasses RAG for persona queries.
        """
        # Step 0: Persistence
        session_id = session_id or "default"

        if self._is_persona_query(question):
            answer = self._get_random_persona_answer()
            self.memory.add_message(session_id, "assistant", answer)
            yield answer
            yield {"sources": []}
            return

        # Step 1: Context-Aware Query Decomposition
        search_queries = [question]
        if include_history:
            search_queries = await self._rewrite_query(question, session_id)

        # Step 2: Add messages for history
        self.memory.add_message(session_id, "user", question)
        
        # Retrieve and merge documents using a Round-Robin strategy to ensure diversity
        query_results = []
        for q in search_queries:
            docs = self.retriever.retrieve(
                query=q,
                top_k=top_k or self.settings.top_k_rerank,
                filter_metadata=filter_metadata
            )
            query_results.append(docs)
        
        all_documents = []
        seen_contents = set()
        
        # Round-Robin: Take 1st from each, then 2nd from each...
        max_depth = max(len(r) for r in query_results) if query_results else 0
        for i in range(max_depth):
            for results in query_results:
                if i < len(results):
                    d = results[i]
                    content_hash = hash(d.content)
                    if content_hash not in seen_contents:
                        all_documents.append(d)
                        seen_contents.add(content_hash)
        
        # Limit and expand window for diversity
        limit = top_k or self.settings.top_k_rerank
        if len(search_queries) > 1:
            limit = min(8, limit * len(search_queries))
            
        documents = all_documents[:limit]
        
        # Build context and messages
        has_docs = len(documents) > 0
        context = self._build_context(documents)
        messages = self._build_messages(
            question=question,
            context=context,
            session_id=session_id if include_history else None,
            has_documents=has_docs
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
        answer = self._cleanup_response(answer)
        self.memory.add_message(session_id, "assistant", answer)
        
        # Yield sources at the end as a structured object
        sources = self._format_sources(documents)
        yield {"sources": sources}
    
    def _build_context(self, documents: List[RetrievedDocument]) -> str:
        """Build context string from retrieved documents."""
        if not documents:
            return "No relevant documents found."
        
        context_parts = []
        
        for i, doc in enumerate(documents, 1):
            # Extract source info
            filename = doc.metadata.get("filename", "Unknown")
            page = doc.metadata.get("page", "")
            
            header = f"SOURCE [{i}] (File: {filename})"
            if page:
                header += f", Page {page}"
            
            context_parts.append(f"--- START SOURCE [{i}] ---\n{header}\n{doc.content}\n--- END SOURCE [{i}] ---")
        
        return "\n\n---\n\n".join(context_parts)
    
    def _build_messages(
        self,
        question: str,
        context: str,
        session_id: Optional[str] = None,
        has_documents: bool = True
    ) -> List[Dict[str, Any]]:
        """Build message list for LLM."""
        system_content = self.system_prompt
        
        # Add a "NO SOURCE" directive if no documents were found
        if not has_documents:
            system_content += "\n\n**IMPORTANT DIRECTIVE**: No relevant documents were found for this query. Do NOT use any citations [1] or source footers. Answer based on general knowledge only."
        else:
            system_content += "\n\n**MULTI-TOPIC ADVISORY**: You have been provided with documents covering MULTIPLE parts of the user request. Ensure you reference and cite from BOTH topics unless one is purely general knowledge."

        messages = [
            {"role": "system", "content": system_content}
        ]
        
        # Add conversation history
        if session_id:
            history = self.memory.get_history(session_id)
            if history:
                messages.extend(history[:-1])
        
        # Add current question with context
        user_message = f"Context Documents:\n{context}\n\nQuestion: {question}"
        messages.append({"role": "user", "content": user_message})
        
        return messages

    def _cleanup_response(self, text: str) -> str:
        """Post-process to remove hallucinated citations [1] if sources look fake."""
        import re
        
        # If the response contains things like "No specific source available" in the text
        # we strip the citation markers [1], [2], etc.
        fake_markers = ["no specific source", "general knowledge", "assumed context", "not directly cited"]
        lower_text = text.lower()
        
        if any(fm in lower_text for fm in fake_markers):
            # Strip numeric citations [1], [2] etc
            text = re.sub(r'\[\d+\]', '', text)
            # Strip source footer section
            text = re.sub(r'---\s*\*\*Sources:\*\*.*$', '', text, flags=re.DOTALL | re.MULTILINE)
            # Clean up double spaces created by removal
            text = text.replace("  ", " ").strip()
            
        return text
    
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
