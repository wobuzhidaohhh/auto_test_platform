@echo off
rem Stop the backend on port 8000
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000 " ^| findstr "LISTENING"') do (
    echo Stopping PID %%a
    taskkill /PID %%a /F >nul 2>&1
)
echo Backend stopped.
timeout /t 2 >nul
