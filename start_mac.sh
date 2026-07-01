#!/usr/bin/env sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT_DIR"

MODE="${MODE:-standalone}"

if [ "$MODE" != "infra" ] && [ "$MODE" != "standalone" ]; then
  echo "MODE must be infra or standalone"
  exit 1
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "created .env from .env.example"
fi

mkdir -p data/uploads \
  data/storage/minio \
  data/storage/milvus \
  data/storage/temporal \
  data/storage/langfuse \
  data/storage/agentledger \
  data/storage/app

if ! docker network inspect infra >/dev/null 2>&1; then
  docker network create infra >/dev/null
  echo "created docker network: infra"
fi

if [ "$MODE" = "standalone" ]; then
  docker compose --profile standalone up -d --build
else
  docker compose up -d --build app worker
fi

PORT=$(grep -E '^APP_PORT=' .env 2>/dev/null | tail -n 1 | cut -d= -f2- || true)
if [ -z "$PORT" ]; then
  PORT=18080
fi

echo "started tingyun services in $MODE mode"
echo "Web UI: http://localhost:$PORT"
docker compose ps
