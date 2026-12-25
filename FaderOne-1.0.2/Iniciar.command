#!/bin/bash
set -e
cd "$(dirname "$0")"
if ! python3 -c 'import sys; assert sys.version_info >= (3,10)'; then
  echo "Instala Python 3.12 o 3.13 desde python.org y vuelve a abrir este archivo."
  exit 1
fi
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
if ! .venv/bin/python -c 'import aiohttp,rtmidi,qrcode' 2>/dev/null; then
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python faderone.py "$@"
