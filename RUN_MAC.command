#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -d .venv ]; then
  python3 -m venv .venv || exit 1
fi
./.venv/bin/python setup_and_run.py
