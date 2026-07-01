#!/usr/bin/env sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT_DIR"

MODE="${MODE:-standalone}"

if [ "$MODE" != "infra" ] && [ "$MODE" != "standalone" ]; then
  echo "MODE must be infra or standalone"
  exit 1
fi

MODE="$MODE" ./stop_mac.sh
MODE="$MODE" ./start_mac.sh
