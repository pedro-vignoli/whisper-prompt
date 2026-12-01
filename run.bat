@echo off
cd /d %~dp0
rem Usa o .venv do projeto; se nao existir, tenta o venv em %USERPROFILE%\.venvs e depois o Python do sistema.
set "PY=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\.venvs\whisper-app\Scripts\pythonw.exe"
if not exist "%PY%" set "PY=pythonw"
start "" "%PY%" app.py
