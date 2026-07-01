#!/usr/bin/env sh
set -eu

echo "stopping container service via PID 1"
kill -TERM 1
