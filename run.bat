@echo off
cd /d "%~dp0"
python -c "import PyQt6, requests" 2>NUL || pip install -r requirements.txt
python -m launcher
pause
