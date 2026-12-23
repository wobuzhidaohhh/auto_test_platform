@echo off
chcp 65001 >nul
rem ============================================================
rem  Open LAN access for the test platform (Streamlit 8501).
rem  右键「以管理员身份运行」本脚本（需要管理员权限才能改防火墙）。
rem ============================================================
net session >nul 2>&1
if errorlevel 1 (
  echo [!] 需要管理员权限：请右键本文件 -^> "以管理员身份运行"
  pause
  exit /b 1
)

echo [1/2] 放行入站 TCP 8501 ...
netsh advfirewall firewall delete rule name="auto-test-platform 8501" >nul 2>&1
netsh advfirewall firewall add rule name="auto-test-platform 8501" dir=in action=allow protocol=TCP localport=8501
if errorlevel 1 (
  echo [!] 放行失败，请确认已用管理员身份运行。
  pause
  exit /b 1
)
echo [OK] 已放行 8501。

echo.
echo [2/2] 你的内网分享地址（把 IP 发给同事，同一局域网/公司 WiFi 即可打开）：
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4"') do (
  for /f "tokens=1" %%b in ("%%a") do echo     http://%%b:8501
)
echo.
echo 提示：需保持后端(8000)与前端(8501)两个窗口不关；本机防火墙放行后无需重启。
pause
