# Enterprise RAG Chatbot

A multi-tenant, low-latency, highly accurate RAG-based chatbot backend for enterprises.

## Features

- 📄 **Multi-format Support**: PDF, DOCX, PPTX, XLSX, images, and more
- 🔍 **Hybrid Search**: Semantic + keyword search for better accuracy
- 💬 **Conversation Memory**: Context-aware follow-up questions
- 📎 **Source Citations**: Every answer includes document references
- 🏢 **Multi-tenant**: Namespace isolation for different organizations
- ⚡ **Low Latency**: Async operations + streaming responses

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set Environment Variables

```bash
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

### 3. Run the Server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Access API Docs

Open http://localhost:8000/docs for interactive API documentation.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/upload` | Upload documents |
| POST | `/api/v1/chat` | Chat with documents |
| POST | `/api/v1/chat/stream` | Streaming chat |
| GET | `/api/v1/documents` | List documents |
| DELETE | `/api/v1/documents/{id}` | Delete document |
| GET | `/api/v1/health` | Health check |

## Project Structure

```
app/
├── main.py           # FastAPI entry point
├── config.py         # Configuration
├── api/              # API routes
├── core/             # RAG engine
├── processing/       # Document processing
├── vectorstore/      # Vector DB operations
└── utils/            # Utilities
```

## Configuration

See `.env.example` for all available configuration options.
