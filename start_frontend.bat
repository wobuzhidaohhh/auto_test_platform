@echo off
rem ============================================================
rem  One-click start frontend (Streamlit, port 8501).
rem  Kills any old process on 8501 first, then starts Streamlit
rem  in a minimized window. Keep that window open.
rem  Requires backend running on 8000 first.
rem ============================================================
cd /d D:\auto-test-platform

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8501 " ^| findstr "LISTENING"') do (
    echo Killing old process on port 8501: PID %%a
    taskkill /PID %%a /F >nul 2>&1
)

echo Starting frontend on http://0.0.0.0:8501 (local: http://127.0.0.1:8501) ...
start "auto-test-frontend" /min python -m streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
echo Done. Local: http://127.0.0.1:8501/?page=ai
echo LAN (share with teammates, same network): http://<your-LAN-IP>:8501
timeout /t 3 >nul
