---
title: Enterprise RAG Chatbot
emoji: 🤖
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# Enterprise RAG Chatbot

A powerful RAG (Retrieval-Augmented Generation) chatbot that answers questions from your documents.

## 🚀 Quick Start on Hugging Face Spaces

### Simple Steps to Deploy:

1. **Fork this repository** to your Hugging Face account
2. **Add your API keys** in the Space Settings → Secrets:
   - `GROQ_API_KEY` - Get free from [Groq Console](https://console.groq.com)
   - `GEMINI_API_KEY` - Get free from [Google AI Studio](https://aistudio.google.com)
3. **Wait for build** - The Space will automatically build and deploy (~5 minutes)
4. **Start chatting!** - Upload documents and ask questions

### What You Need:
- A Hugging Face account (free)
- At least one API key (Groq or Gemini - both are free)

## 📋 Features

- 📄 **Upload Documents**: PDF, Word, PowerPoint, Excel, images
- 💬 **Smart Chat**: Ask questions about your documents
- 🧠 **Conversation Memory**: Remembers your chat history
- ⚡ **Fast Responses**: Redis caching for repeated questions
- 📎 **Source Citations**: Every answer shows where it came from

## 🔧 Configuration via Environment Variables

Set these in your Space's Settings → Secrets:

| Variable | Required | Description |
|----------|----------|-------------|
| `GROQ_API_KEY` | Yes* | Groq API key for LLM |
| `GEMINI_API_KEY` | Yes* | Gemini API key for embeddings |
| `OPENAI_API_KEY` | No | OpenAI key (alternative) |
| `REDIS_URL` | No | Redis URL for caching |
| `CACHE_ENABLED` | No | Enable/disable caching (default: true) |

*At least one LLM API key is required.

## 📖 API Documentation

Once running, visit:
- **Swagger UI**: `https://your-space.hf.space/docs`
- **ReDoc**: `https://your-space.hf.space/redoc`

## 💡 Simple Explanation

**What does this do?**

Think of this as a smart assistant that reads your documents (PDFs, Word files, etc.) and then answers questions about them. Upload your company's handbook, and then ask "What's our vacation policy?" - it will find the answer and tell you exactly which page it's on!

**How does it work?**

1. You upload documents
2. The system "reads" and remembers them
3. When you ask a question, it finds relevant parts
4. AI generates an answer based on your documents
5. It shows you exactly where it found the information

**Why is it fast?**

If someone already asked the same question, we saved the answer. Next time anyone asks, we give them the saved answer instead of asking the AI again. This is called "caching" - like reusing notes instead of re-doing homework!
