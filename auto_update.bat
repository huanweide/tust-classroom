@echo off
chcp 65001 >nul
REM ═══════════════════════════════════════════
REM TUST 空闲教室 — 每日自动更新
REM
REM 流程: 刷新今天起 7 天(覆盖旧值) → 逐日校验 → 导出 → 推送 GitHub Pages
REM 用法:
REM   双击立刻执行一次
REM   或运行 install_scheduler.bat 注册为每天 07:00 + 开机补跑
REM 前提: 本机已连 aTrust，且专用 Edge Profile 登录态有效
REM ═══════════════════════════════════════════
cd /d "%~dp0"

set PYEXE=py -3
set LOGFILE=data\auto_update.log
if not exist data mkdir data

echo [%date% %time%] ========== 开始每日更新 ========== >> %LOGFILE%
echo [%date% %time%] 执行 daily_update.py --days 7 >> %LOGFILE%
%PYEXE% daily_update.py --days 7 >> %LOGFILE% 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] 更新失败 exit=%ERRORLEVEL% >> %LOGFILE%
    echo 更新失败，查看 %LOGFILE%
    exit /b 1
)
echo [%date% %time%] ========== 更新完成 ========== >> %LOGFILE%
echo 更新完成! GitHub Pages 将在 1-2 分钟内生效
echo 查看日志: %LOGFILE%
