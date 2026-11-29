@echo off
REM Start the system with a double click: server + control panel in the browser
cd /d "%~dp0"
call venv\Scripts\activate.bat
start "" cmd /c "timeout /t 8 /nobreak >nul && start http://localhost:8000/control"
python server.py
pause
