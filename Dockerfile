# Stage 1: Build the Frontend
FROM node:18-alpine as builder

WORKDIR /app/frontend

# Copy dependencies first for caching
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

# Copy source and build
COPY frontend/ ./
RUN npm run build

# Stage 2: Python Backend
FROM python:3.10-slim

WORKDIR /app

# Create a non-root user for security (and HF Spaces compliance)
RUN useradd -m -u 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH"
ENV PYTHONUNBUFFERED=1

# Install Python dependencies
COPY --chown=user:user backend/requirements.txt requirements.txt
RUN pip install --no-cache-dir --upgrade -r requirements.txt

# Copy backend code
COPY --chown=user:user backend/ .

# Copy built frontend assets from builder stage
# We put them exactly where app/main.py expects them: frontend/dist
COPY --from=builder --chown=user:user /app/frontend/dist ./frontend/dist

# Expose the standard HF Spaces port
EXPOSE 7860

# Run the server
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
