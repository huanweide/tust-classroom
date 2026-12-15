@echo off
chcp 65001 >nul
REM 每月认证提醒：打开专用 Edge 的 aTrust/CAS 页面，人工完成滑块验证
set PROFILE=%LOCALAPPDATA%\tust-classroom\edge-cdp-profile
set EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
set URL=https://ztvpn.tust.edu.cn/portal/#/app_center

if not exist "%PROFILE%" mkdir "%PROFILE%"
start "TUST aTrust 认证" "%EDGE%" ^
  --remote-debugging-port=9222 ^
  --user-data-dir="%PROFILE%" ^
  --no-first-run ^
  --no-default-browser-check ^
  "%URL%"

echo 已打开 aTrust 认证页，请完成一次滑块验证。
