@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name MiniLauncher main.py
echo.
echo Built exe: dist\MiniLauncher.exe
pause
