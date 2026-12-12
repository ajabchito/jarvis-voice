#!/bin/bash
# Starts the always-on listener inside the project's virtualenv.
cd "$(dirname "$0")" || exit 1
if [ -n "$JARVIS_VENV" ]; then VENV="$JARVIS_VENV"
elif [ -d .venv ]; then VENV=".venv"
else VENV="$HOME/jarvis-voz"; fi
source "$VENV/bin/activate"
exec python3 listen.py
