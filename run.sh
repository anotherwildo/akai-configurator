#!/usr/bin/env bash
# Run straight from this folder without installing (needs: pip install PySide6).
cd "$(dirname "$0")" && exec python3 -m ouroboros_controllers "$@"
