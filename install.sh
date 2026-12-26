#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
sha256sum -c models/SHA256SUMS
"${PYTHON:-python3}" -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -c 'from vision import Detector; Detector(); import sqlcipher3'
echo "Ready. Start the demo with ./run.sh"
