"""
File upload API routes.
Handles document upload, processing, and indexing.
"""

import os
import shutil
from pathlib import Path
from typing import List, Optional
from datetime import datetime
import uuid

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, BackgroundTasks
from pydantic import BaseModel

from app.config import get_settings
from app.api.dependencies import get_app_state
from app.utils.logger import logger


router = APIRouter(prefix="/upload", tags=["Documents"])


# ======================
# Request/Response Models
# ======================

class UploadResponse(BaseModel):
    """Response after document upload."""
    message: str
    document_id: str
    filename: str
    chunks_created: int
    processing_time_ms: float


class BatchUploadResponse(BaseModel):
    """Response after batch upload."""
    message: str
    total_files: int
    successful: int
    failed: int
    documents: List[UploadResponse]
    errors: List[dict]


class DocumentInfo(BaseModel):
    """Document information."""
    id: str
    filename: str
    metadata: dict


class DocumentListResponse(BaseModel):
    """Response for document listing."""
    total: int
    documents: List[DocumentInfo]


# ======================
# Helper Functions
# ======================

async def save_upload_file(file: UploadFile, upload_dir: Path) -> Path:
    """Save uploaded file to disk."""
    # Generate unique filename to avoid collisions
    ext = Path(file.filename).suffix
    unique_name = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    file_path = upload_dir / unique_name
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    return file_path


def validate_file(file: UploadFile) -> None:
    """Validate uploaded file."""
    settings = get_settings()
    
    # Check file extension
    ext = Path(file.filename).suffix.lower().lstrip(".")
    if ext not in settings.allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"File type '.{ext}' not allowed. Allowed: {settings.allowed_extensions}"
        )
    
    # Check file size (estimate from content-length header)
    # Note: For exact size checking, we'd need to read the file
    if file.size and file.size > settings.max_file_size_mb * 1024 * 1024:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size: {settings.max_file_size_mb}MB"
        )


# ======================
# API Endpoints
# ======================

@router.post("", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    namespace: Optional[str] = Form(default="default"),
    metadata: Optional[str] = Form(default=None)
) -> UploadResponse:
    """
    Upload and index a single document.
    
    Supports: PDF, DOCX, PPTX, XLSX, TXT, MD, CSV, and images.
    
    - **file**: The document file to upload
    - **namespace**: Optional namespace for multi-tenancy (default: "default")
    - **metadata**: Optional JSON string with additional metadata
    """
    import time
    import json
    
    start_time = time.time()
    
    # Validate file
    validate_file(file)
    
    app_state = get_app_state()
    settings = get_settings()
    
    # Ensure upload directory exists
    upload_dir = Path(settings.upload_path)
    upload_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        # Save file
        file_path = await save_upload_file(file, upload_dir)
        logger.info(f"Saved uploaded file: {file_path}")
        
        # Parse optional metadata
        extra_metadata = {}
        if metadata:
            try:
                extra_metadata = json.loads(metadata)
            except json.JSONDecodeError:
                logger.warning("Invalid metadata JSON, ignoring")
        
        # Set namespace
        app_state.set_namespace(namespace)
        
        # Load and process document
        documents = app_state.document_loader.load(str(file_path))
        
        # Chunk documents
        chunks = app_state.chunker.chunk_documents(documents)
        
        # Add extra metadata
        document_id = uuid.uuid4().hex[:12]
        for chunk in chunks:
            chunk.metadata["document_id"] = document_id
            chunk.metadata["upload_time"] = datetime.now().isoformat()
            chunk.metadata["namespace"] = namespace
            chunk.metadata.update(extra_metadata)
        
        # Index chunks
        app_state.vector_store.add_chunks(chunks)
        
        # Refresh keyword index
        app_state.rag_engine.retriever.refresh_keyword_index()
        
        processing_time = (time.time() - start_time) * 1000
        
        logger.info(
            f"Indexed document: {file.filename} "
            f"({len(chunks)} chunks, {processing_time:.0f}ms)"
        )
        
        return UploadResponse(
            message="Document uploaded and indexed successfully",
            document_id=document_id,
            filename=file.filename,
            chunks_created=len(chunks),
            processing_time_ms=round(processing_time, 2)
        )
        
    except Exception as e:
        logger.error(f"Error processing upload: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/batch", response_model=BatchUploadResponse)
async def upload_batch(
    files: List[UploadFile] = File(...),
    namespace: Optional[str] = Form(default="default")
) -> BatchUploadResponse:
    """
    Upload and index multiple documents at once.
    
    - **files**: List of document files to upload
    - **namespace**: Optional namespace for multi-tenancy
    """
    results = []
    errors = []
    
    for file in files:
        try:
            result = await upload_document(
                file=file,
                namespace=namespace
            )
            results.append(result)
        except HTTPException as e:
            errors.append({
                "filename": file.filename,
                "error": e.detail
            })
        except Exception as e:
            errors.append({
                "filename": file.filename,
                "error": str(e)
            })
    
    return BatchUploadResponse(
        message=f"Processed {len(files)} files",
        total_files=len(files),
        successful=len(results),
        failed=len(errors),
        documents=results,
        errors=errors
    )


@router.get("/documents", response_model=DocumentListResponse)
async def list_documents(
    namespace: Optional[str] = "default",
    limit: int = 100,
    offset: int = 0
) -> DocumentListResponse:
    """
    List all indexed documents.
    
    - **namespace**: Filter by namespace
    - **limit**: Maximum documents to return
    - **offset**: Pagination offset
    """
    app_state = get_app_state()
    app_state.set_namespace(namespace)
    
    # Get all documents grouped by document_id
    all_chunks = app_state.vector_store.list_documents(limit=10000)
    
    # Group by document_id
    doc_map = {}
    for chunk in all_chunks:
        doc_id = chunk["metadata"].get("document_id", chunk["id"])
        if doc_id not in doc_map:
            doc_map[doc_id] = {
                "id": doc_id,
                "filename": chunk["metadata"].get("filename", "Unknown"),
                "metadata": {
                    k: v for k, v in chunk["metadata"].items()
                    if k in ["upload_time", "format", "namespace"]
                }
            }
    
    documents = list(doc_map.values())[offset:offset + limit]
    
    return DocumentListResponse(
        total=len(doc_map),
        documents=[DocumentInfo(**doc) for doc in documents]
    )


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: str,
    namespace: Optional[str] = "default"
) -> dict:
    """
    Delete a document and all its chunks.
    
    - **document_id**: The document ID to delete
    - **namespace**: The namespace containing the document
    """
    app_state = get_app_state()
    app_state.set_namespace(namespace)
    
    # Get document info first to find filename
    all_chunks = app_state.vector_store.list_documents(limit=100)
    filename_to_delete = None
    for chunk in all_chunks:
        if chunk["metadata"].get("document_id") == document_id:
            filename_to_delete = chunk["metadata"].get("filename")
            break

    # Delete by document_id metadata
    deleted_count = app_state.vector_store.delete_by_metadata({
        "document_id": document_id
    })
    
    if deleted_count == 0:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # Also delete the physical file if we found the name
    if filename_to_delete:
        settings = get_settings()
        # Note: the filename in storage might have a uuid prefix
        upload_dir = Path(settings.upload_path)
        # Search for file that ends with this filename or matches uuid pattern
        # Since we use unique_name = f"{uuid.uuid4().hex[:8]}_{file.filename}"
        for p in upload_dir.glob(f"*_{filename_to_delete}"):
            try:
                os.remove(p)
                logger.info(f"Deleted physical file: {p}")
            except Exception as e:
                logger.error(f"Failed to delete physical file {p}: {e}")
    
    # Refresh keyword index
    app_state.rag_engine.retriever.refresh_keyword_index()
    
    logger.info(f"Deleted document {document_id}: {deleted_count} chunks removed")
    
    return {
        "message": "Document deleted successfully",
        "document_id": document_id,
        "chunks_deleted": deleted_count
    }
