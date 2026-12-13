@echo off
rem Version 2 (redesign working copy): backend + frontend + Ollama check.
cd /d "%~dp0"
backend\.venv\Scripts\python.exe scripts\run_dev.py %*
pause
