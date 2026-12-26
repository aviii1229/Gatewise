#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
export OPENBLAS_NUM_THREADS=1
exec .venv/bin/python -m uvicorn app:app --host "${HOST:-127.0.0.1}" --port "${PORT:-3000}" --no-access-log --no-proxy-headers "$@"
