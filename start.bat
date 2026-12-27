@echo off
title JARVIS - Personal AI Desktop Assistant
echo Starting JARVIS on http://localhost:8000 ...
echo (Tip: Open http://localhost:8000 in Chrome or Edge for best voice mic support)
start "" http://localhost:8000
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
