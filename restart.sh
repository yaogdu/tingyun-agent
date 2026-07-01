#!/usr/bin/env sh
set -eu

echo "restarting container service via PID 1"
kill -HUP 1
