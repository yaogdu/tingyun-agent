#!/usr/bin/env sh
set -eu

mkdir -p data/uploads \
  data/storage/minio \
  data/storage/milvus \
  data/storage/temporal \
  data/storage/langfuse \
  data/storage/agentledger \
  data/storage/app

if [ ! -f .env ]; then
  cp .env.example .env
  echo "created .env from .env.example"
fi

if grep -q "DEEPSEEK_API_KEY=replace-me" .env; then
  echo "warning: please set DEEPSEEK_API_KEY in .env"
fi

if grep -q "FASTGPT_EMBEDDING_API_KEY=replace-me" .env; then
  echo "info: FASTGPT_EMBEDDING_API_KEY is only required when selecting the FastGPT BGE-M3 model"
fi

echo "bootstrap completed"
