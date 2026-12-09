# Stage 1: Build React + Vite frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# Stage 2: Python FastAPI backend + built static UI
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONPATH=/app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY frontend/src/repo-indexer/ ./frontend/src/repo-indexer/
COPY --from=frontend-builder /frontend/dist/ ./backend/static/

EXPOSE 8000
CMD ["uvicorn", "main:app", "--app-dir", "/app/backend", "--host", "0.0.0.0", "--port", "8000"]