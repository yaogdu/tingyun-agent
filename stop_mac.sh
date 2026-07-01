#!/usr/bin/env sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT_DIR"

MODE="${MODE:-standalone}"

if [ "$MODE" != "infra" ] && [ "$MODE" != "standalone" ]; then
  echo "MODE must be infra or standalone"
  exit 1
fi

if [ "$MODE" = "standalone" ]; then
  docker compose --profile standalone down
else
  docker compose stop app worker
fi

echo "stopped tingyun services in $MODE mode"
