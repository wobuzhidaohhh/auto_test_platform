@echo off
rem ============================================================
rem  One-click start backend (port 8000). Double-click to run.
rem  Kills any old process on 8000 first, then starts uvicorn
rem  in a minimized window. Keep that window open.
rem ============================================================
cd /d D:\auto-test-platform

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000 " ^| findstr "LISTENING"') do (
    echo Killing old process on port 8000: PID %%a
    taskkill /PID %%a /F >nul 2>&1
)

echo Starting backend on http://127.0.0.1:8000 ...
start "auto-test-backend" /min python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
echo Done. Swagger: http://127.0.0.1:8000/docs
timeout /t 3 >nul
