#!/usr/bin/env bash
# Menyiapkan virtual environment, dependensi, stub Protobuf, lalu menguji.
set -euo pipefail
cd "$(dirname "$0")"

PY=""
for c in python3.11 python3.10 python3.12 python3.13 python3; do
  if command -v "$c" >/dev/null 2>&1 &&
     "$c" -c 'import sys; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 13)))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10-3.13 tidak ditemukan. Pasang dengan: brew install python@3.11" >&2
  exit 1
fi

echo "== Memakai $($PY --version)"
"$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements-dev.txt
.venv/bin/python -m grpc_tools.protoc -I. --python_out=. telemetry.proto
.venv/bin/python -m unittest discover -s tests
echo "== Selesai. Buka folder ini di VS Code, lalu tekan F5."
