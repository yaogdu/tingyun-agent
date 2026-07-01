#!/usr/bin/env sh
set -eu

SERVICE="${1:-${SERVICE:-app}}"
HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8000}"
child_pid=""
restart_requested=0

start_service() {
  case "$SERVICE" in
    app|api)
      uvicorn src.app:app --host "$HOST" --port "$PORT"
      ;;
    worker)
      python -m src.worker
      ;;
    embedding)
      uvicorn src.embedding_service:app --host "$HOST" --port "$PORT"
      ;;
    *)
      echo "unknown SERVICE: $SERVICE"
      echo "expected one of: app, worker, embedding"
      exit 1
      ;;
  esac
}

stop_child() {
  if [ -n "$child_pid" ] && kill -0 "$child_pid" 2>/dev/null; then
    kill -TERM "$child_pid" 2>/dev/null || true
    wait "$child_pid" 2>/dev/null || true
  fi
}

on_term() {
  stop_child
  exit 0
}

on_hup() {
  restart_requested=1
  stop_child
}

trap on_term TERM INT
trap on_hup HUP

while true; do
  echo "starting service: $SERVICE"
  start_service &
  child_pid="$!"
  status=0
  wait "$child_pid" || status="$?"
  child_pid=""
  if [ "$restart_requested" = "1" ]; then
    restart_requested=0
    echo "restarting service: $SERVICE"
    continue
  fi
  exit "$status"
done
