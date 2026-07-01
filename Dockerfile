FROM node:22-alpine AS web-build
WORKDIR /web
COPY web/package.json web/package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY web/ ./
RUN npm run build

FROM python:3.11-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config ./config
COPY data/knowledge ./data/knowledge
COPY src ./src
COPY docs ./docs
COPY start.sh restart.sh stop.sh ./
COPY --from=web-build /web/dist ./web/dist

RUN mkdir -p /app/data/uploads /app/data/storage/minio /app/data/storage/milvus /app/data/storage/temporal /app/data/storage/langfuse /app/data/storage/agentledger /app/data/storage/app
RUN chmod +x /app/start.sh /app/restart.sh /app/stop.sh

EXPOSE 8000
CMD ["./start.sh"]
