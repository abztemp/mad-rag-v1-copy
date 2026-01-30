"""
Chat API routes.
Handles chat queries with RAG and streaming responses.
"""

from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from app.api.dependencies import get_app_state
from app.utils.logger import logger


router = APIRouter(prefix="/chat", tags=["Chat"])


# ======================
# Request/Response Models
# ======================

class ChatRequest(BaseModel):
    """Chat request payload."""
    message: str = Field(..., description="The user's question or message")
    session_id: Optional[str] = Field(
        default=None,
        description="Session ID for conversation continuity"
    )
    namespace: Optional[str] = Field(
        default="default",
        description="Namespace/tenant for document retrieval"
    )
    top_k: Optional[int] = Field(
        default=None,
        description="Number of documents to retrieve"
    )
    include_history: bool = Field(
        default=True,
        description="Whether to include conversation history"
    )
    filter_metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional metadata filter for retrieval"
    )
    
    @property
    def safe_filter_metadata(self) -> Optional[Dict[str, Any]]:
        """Return None if filter_metadata is empty dict, otherwise return it."""
        if self.filter_metadata is not None and len(self.filter_metadata) == 0:
            return None
        return self.filter_metadata


class SourceDocument(BaseModel):
    """Source document reference."""
    filename: str
    relevance_score: float
    page: Optional[int] = None
    slide: Optional[int] = None
    sheet: Optional[str] = None
    preview: str


class ChatResponse(BaseModel):
    """Chat response payload."""
    answer: str
    session_id: str
    sources: List[SourceDocument]
    tokens_used: Optional[int] = None


class SessionSummary(BaseModel):
    """Simple summary of a chat session."""
    session_id: str
    last_message: Optional[str] = None
    message_count: int
    created_at: Optional[str] = None

class ConversationHistory(BaseModel):
    """Conversation history response."""
    session_id: str
    messages: List[Dict[str, str]]
    message_count: int


# ======================
# API Endpoints
# ======================

@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """
    Send a message and get a response from the RAG chatbot.
    
    The chatbot will:
    1. Retrieve relevant documents from the knowledge base
    2. Generate an answer based on the retrieved context
    3. Include source citations in the response
    
    If session_id is provided, conversation history is maintained.
    """
    app_state = get_app_state()
    app_state.set_namespace(request.namespace)
    
    try:
        # Sanitize filter_metadata - convert empty dict to None
        filter_metadata = request.filter_metadata
        if filter_metadata is not None and len(filter_metadata) == 0:
            filter_metadata = None
        
        # Query the RAG engine
        response = await app_state.rag_engine.query(
            question=request.message,
            session_id=request.session_id,
            top_k=request.top_k,
            filter_metadata=filter_metadata,
            include_history=request.include_history
        )
        
        logger.info(
            f"Chat response generated: session={response.session_id}, "
            f"tokens={response.tokens_used}"
        )
        
        return ChatResponse(
            answer=response.answer,
            session_id=response.session_id,
            sources=[SourceDocument(**s) for s in response.sources],
            tokens_used=response.tokens_used
        )
        
    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stream")
async def chat_stream(request: ChatRequest):
    """
    Send a message and get a streaming response from the RAG chatbot.
    
    Uses Server-Sent Events (SSE) for real-time streaming.
    The response streams as it's generated for lower perceived latency.
    """
    app_state = get_app_state()
    app_state.set_namespace(request.namespace)
    
    async def generate():
        """Async generator for SSE events."""
        try:
            # Sanitize filter_metadata
            filter_metadata = request.filter_metadata
            if filter_metadata is not None and len(filter_metadata) == 0:
                filter_metadata = None
            
            import json
            async for chunk in app_state.rag_engine.query_stream(
                question=request.message,
                session_id=request.session_id,
                top_k=request.top_k,
                filter_metadata=filter_metadata,
                include_history=request.include_history
            ):
                if isinstance(chunk, dict):
                    # For sources, send as JSON string
                    yield {
                        "event": "message",
                        "data": json.dumps(chunk)
                    }
                else:
                    # For text chunks, send as raw string
                    yield {
                        "event": "message",
                        "data": chunk
                    }
            
            # Signal completion
            yield {
                "event": "done",
                "data": ""
            }
            
        except Exception as e:
            logger.error(f"Streaming error: {e}")
            yield {
                "event": "error",
                "data": str(e)
            }
    
    return EventSourceResponse(generate())


@router.get("/history/{session_id}", response_model=ConversationHistory)
async def get_conversation_history(session_id: str) -> ConversationHistory:
    """
    Get the conversation history for a session.
    
    - **session_id**: The session ID to retrieve history for
    """
    app_state = get_app_state()
    
    session = app_state.memory.get_session(session_id)
    if session is None:
        raise HTTPException(
            status_code=404,
            detail="Session not found or has expired"
        )
    
    history = session.get_history()
    
    return ConversationHistory(
        session_id=session_id,
        messages=history,
        message_count=len(history)
    )


@router.delete("/history/{session_id}")
async def clear_conversation_history(session_id: str) -> dict:
    """
    Clear the conversation history for a session.
    
    - **session_id**: The session ID to clear
    """
    app_state = get_app_state()
    
    success = app_state.rag_engine.clear_session(session_id)
    
    if not success:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )
    
    return {
        "message": "Conversation history cleared",
        "session_id": session_id
    }


@router.get("/sessions", response_model=List[SessionSummary])
async def list_sessions() -> List[SessionSummary]:
    """
    Get all active conversation sessions.
    
    SIMPLE EXPLANATION:
    This lists all your current chat threads so you can switch between them!
    """
    app_state = get_app_state()
    sessions = app_state.memory._sessions.values()
    
    results = []
    for s in sessions:
        # Prioritize manual title in metadata
        if s.metadata.get("title"):
            title = s.metadata["title"]
        else:
            # Get the first user message as the "title" if possible, otherwise use last message
            user_msgs = [m for m in s.messages if m.role == "user"]
            if user_msgs:
                title = user_msgs[0].content
            else:
                title = "New Chat"
            
        # Truncate title for summary
        if len(title) > 40:
            title = title[:37] + "..."
            
        results.append(SessionSummary(
            session_id=s.session_id,
            last_message=title,
            message_count=len(s.messages),
            created_at=s.created_at.isoformat() if hasattr(s, 'created_at') else None
        ))
    
    return sorted(results, key=lambda x: x.created_at if hasattr(x, 'created_at') else x.session_id, reverse=True)


@router.post("/session")
async def create_session(namespace: Optional[str] = "default") -> dict:
    """
    Create a new conversation session.
    
    Returns a new session ID that can be used for subsequent chat requests.
    
    - **namespace**: Optional namespace for the session
    """
    app_state = get_app_state()
    app_state.set_namespace(namespace)
    
    session_id = app_state.memory.create_session(
        metadata={"namespace": namespace}
    )
    
    return {
        "session_id": session_id,
        "namespace": namespace,
        "message": "Session created successfully"
    }


@router.patch("/session/{session_id}")
async def rename_session(session_id: str, title: str) -> dict:
    """
    Rename a conversation session persistently.
    """
    app_state = get_app_state()
    session = app_state.memory.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session.metadata["title"] = title
    return {"status": "success", "session_id": session_id, "title": title}


@router.delete("/session/{session_id}")
async def delete_session(session_id: str) -> dict:
    """
    Permanently delete a conversation session.
    """
    app_state = get_app_state()
    success = app_state.memory.delete_session(session_id)
    if not success:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return {"status": "success", "message": "Session deleted", "session_id": session_id}
