#!/bin/sh
# Runs flaky-detector through the virtual environment's Python.
# Uses .venv in this folder, or in the repo root above it.
here="$(cd "$(dirname "$0")" && pwd)"
for venv in "$here/.venv" "$here/../.venv"; do
  if [ -x "$venv/bin/python" ]; then
    exec "$venv/bin/python" -m flaky_detector "$@"
  fi
done
echo 'No .venv found. See README.md, "Set up and run".' >&2
exit 1
