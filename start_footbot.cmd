@echo off
cd /d "%~dp0"
title Footbot local server
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing. Set up .venv first.
  pause
  exit /b 1
)
echo Starting Footbot at http://127.0.0.1:8000/
echo Keep this window open. Press Ctrl+C to stop the server.
".venv\Scripts\python.exe" app.py
pause
