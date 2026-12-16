@echo off
cd /d "%~dp0"
set PYTHONPATH=
set PYTHONHOME=
.venv\Scripts\python.exe setup_login.py
