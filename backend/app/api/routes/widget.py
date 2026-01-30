"""
Widget API routes for embeddable chatbot.

SIMPLE EXPLANATION:
This is like a special entrance for the chatbot widget.
Instead of the normal main entrance (the regular API), this entrance:
1. Checks your company keycard (bot key)
2. Makes sure you're from an allowed website
3. Gives you access only to your company's chatbot

This keeps things secure while letting websites embed the chatbot.
"""

from typing import Optional, Dict, Any

from fastapi import APIRouter, HTTPException, Header, Request
from pydantic import BaseModel, Field

from app.api.dependencies import get_app_state
from app.core.bot_keys import get_bot_key_manager
from app.utils.logger import logger


router = APIRouter(prefix="/widget", tags=["Widget"])


# ======================
# Request/Response Models
# ======================

class WidgetChatRequest(BaseModel):
    """Chat request from widget."""
    message: str = Field(..., description="The user's question")
    session_id: Optional[str] = Field(default=None, description="Session ID for continuity")


class WidgetChatResponse(BaseModel):
    """Chat response for widget."""
    answer: str
    session_id: str
    sources: list
    from_cache: bool = False


class BotKeyCreateRequest(BaseModel):
    """Request to create a new bot key."""
    namespace: str = Field(..., description="Company namespace")
    name: str = Field(..., description="Bot name (e.g., 'Acme Support Bot')")
    allowed_origins: list = Field(
        default=["*"],
        description="List of allowed website origins"
    )
    rate_limit_rpm: int = Field(
        default=60,
        description="Max requests per minute"
    )


class BotKeyResponse(BaseModel):
    """Response with bot key details."""
    key: str
    namespace: str
    name: str
    allowed_origins: list
    is_active: bool


# ======================
# Widget Chat Endpoints
# ======================

@router.post("/chat", response_model=WidgetChatResponse)
async def widget_chat(
    request: WidgetChatRequest,
    req: Request,
    x_bot_key: str = Header(..., description="Bot key for authentication")
):
    """
    Chat endpoint for embedded widgets.
    
    SIMPLE EXPLANATION:
    This is the main chat function for the widget. When someone types
    a message in the widget on your website, it comes here.
    
    We check the bot key to make sure it's valid, then process the
    chat just like the normal chatbot, but using that company's documents.
    
    Headers required:
    - X-Bot-Key: Your unique bot key
    """
    # Get the origin of the request
    origin = req.headers.get("origin", "")
    
    # Validate bot key
    manager = get_bot_key_manager()
    bot_key = manager.validate_key(x_bot_key, origin)
    
    if not bot_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or unauthorized bot key"
        )
    
    # Check rate limit
    if not manager.check_rate_limit(x_bot_key):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please wait before making more requests."
        )
    
    # Get app state and set namespace for this company
    app_state = get_app_state()
    app_state.set_namespace(bot_key.namespace)
    
    try:
        # Query the RAG engine
        response = app_state.rag_engine.query(
            question=request.message,
            session_id=request.session_id,
            include_history=True  # Widgets use conversation history
        )
        
        logger.info(f"Widget chat for namespace '{bot_key.namespace}': {request.message[:50]}...")
        
        return WidgetChatResponse(
            answer=response.answer,
            session_id=response.session_id,
            sources=response.sources,
            from_cache=response.from_cache
        )
        
    except Exception as e:
        logger.error(f"Widget chat error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/session")
async def create_widget_session(
    x_bot_key: str = Header(..., description="Bot key for authentication")
):
    """
    Create a new chat session for a widget.
    
    SIMPLE EXPLANATION:
    When someone opens the widget on a website, we create a new
    "conversation room" for them. This session ID is used to
    remember what they talked about before.
    """
    # Validate bot key
    manager = get_bot_key_manager()
    bot_key = manager.validate_key(x_bot_key)
    
    if not bot_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid bot key"
        )
    
    app_state = get_app_state()
    session_id = app_state.memory.create_session(
        metadata={"namespace": bot_key.namespace, "source": "widget"}
    )
    
    return {
        "session_id": session_id,
        "namespace": bot_key.namespace,
        "bot_name": bot_key.name
    }


# ======================
# Bot Key Management Endpoints
# ======================

@router.post("/keys", response_model=BotKeyResponse)
async def create_bot_key(request: BotKeyCreateRequest):
    """
    Create a new bot key for widget access.
    
    SIMPLE EXPLANATION:
    This creates a new "ID card" (bot key) for a company.
    The company uses this key in their widget to connect to their chatbot.
    
    In production, you'd want to protect this endpoint with admin auth!
    """
    manager = get_bot_key_manager()
    
    bot_key = manager.generate_key(
        namespace=request.namespace,
        name=request.name,
        allowed_origins=request.allowed_origins,
        rate_limit_rpm=request.rate_limit_rpm
    )
    
    return BotKeyResponse(
        key=bot_key.key,
        namespace=bot_key.namespace,
        name=bot_key.name,
        allowed_origins=bot_key.allowed_origins,
        is_active=bot_key.is_active
    )


@router.get("/keys")
async def list_bot_keys(namespace: Optional[str] = None):
    """
    List all bot keys, optionally filtered by namespace.
    
    In production, protect this with admin auth!
    """
    manager = get_bot_key_manager()
    keys = manager.list_keys(namespace)
    
    return {
        "total": len(keys),
        "keys": [
            {
                "key": k.key,
                "namespace": k.namespace,
                "name": k.name,
                "is_active": k.is_active,
                "created_at": k.created_at.isoformat()
            }
            for k in keys
        ]
    }


@router.delete("/keys/{key}")
async def revoke_bot_key(key: str):
    """
    Revoke a bot key (deactivate it).
    
    SIMPLE EXPLANATION:
    If a company's keycard is lost or stolen, we can deactivate it here.
    The widget will stop working until they get a new key.
    """
    manager = get_bot_key_manager()
    success = manager.revoke_key(key)
    
    if not success:
        raise HTTPException(status_code=404, detail="Bot key not found")
    
    return {"message": "Bot key revoked successfully"}
