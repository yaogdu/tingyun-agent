#!/usr/bin/env sh
set -eu

BASE_URL="${BASE_URL:-http://localhost:18080}"

curl -fsS "$BASE_URL/api/status" >/tmp/tingyun_status.json
echo "status ok"

curl -fsS -X POST \
  -H "Content-Type: application/json" \
  -d '{"knowledge_base_id":"sample-kb"}' \
  "$BASE_URL/api/reindex" >/tmp/tingyun_reindex.json
echo "reindex request ok"

if [ ! -f .env ] || grep -q "DEEPSEEK_API_KEY=replace-me" .env || grep -q "^DEEPSEEK_API_KEY=$" .env; then
  echo "skip ask: DEEPSEEK_API_KEY is not configured"
  exit 0
fi

curl -fsS \
  -H "Content-Type: application/json" \
  -d '{"agent_id":"default-rag-agent","question":"发布前需要完成哪些检查？","history":[]}' \
  "$BASE_URL/api/ask" >/tmp/tingyun_ask.json
echo "ask ok"
