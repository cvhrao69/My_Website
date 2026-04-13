@echo off
REM Start the dashboard web server and open in browser
cd /d "%~dp0"
echo Starting dashboard at http://localhost:8080
start http://localhost:8080
python server.py
pause

