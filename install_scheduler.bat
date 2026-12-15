@echo off
chcp 65001 >nul
REM ═══════════════════════════════════════════
REM TUST 空闲教室 — 安装 Windows 任务计划程序
REM
REM 效果:把 auto_update.bat 注册成后台任务,
REM      每天 RUN_TIME 跑一次 + 开机补跑一次(错过定时则开机后补上)。
REM      刷新今天起 7 天 → 校验 → 导出 → 推送 GitHub Pages。
REM
REM 用法:管理员身份双击运行一次即可。
REM 卸载:双击 uninstall_scheduler.bat
REM ═══════════════════════════════════════════

net session >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [错误] 请右键「以管理员身份运行」此脚本
    pause
    exit /b 1
)

cd /d "%~dp0"
set SCRIPT=%~dp0auto_update.bat
set TASKNAME=TUST_Classroom_AutoUpdate
set RUN_TIME=07:00

REM ── 检查是否已存在同名任务 ──
schtasks /Query /TN "%TASKNAME%" >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    echo [提示] 任务 %TASKNAME% 已存在,先删除再重建...
    schtasks /Delete /TN "%TASKNAME%" /F >nul 2>&1
)

REM ── 创建任务: 每天 RUN_TIME 触发一次 ──
echo [安装] 创建任务 %TASKNAME% (每天 %RUN_TIME%) ...
schtasks /Create /TN "%TASKNAME%" /TR "\"%~dp0auto_update.bat\"" /SC DAILY /ST %RUN_TIME% /F >nul
if %ERRORLEVEL% NEQ 0 (
    echo [错误] schtasks 创建失败,exit=%ERRORLEVEL%
    pause
    exit /b 1
)

REM ── 开机补跑: 若 07:00 时电脑没开，开机后尽快补跑一次 ──
schtasks /Create /TN "%TASKNAME%_Boot" /TR "\"%~dp0auto_update.bat\"" /SC ONSTART /F >nul
if %ERRORLEVEL% NEQ 0 (
    echo [警告] ONSTART 触发器注册失败,主任务已生效,不影响核心功能
)

REM ── 注册 URP 会话保活任务(每25分钟,防 CAS 空闲超时导致爬虫失败) ──
set KEEPALIVE_TASK=TUST_Classroom_KeepAlive
schtasks /Query /TN "%KEEPALIVE_TASK%" >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    echo [提示] 任务 %KEEPALIVE_TASK% 已存在,先删除再重建...
    schtasks /Delete /TN "%KEEPALIVE_TASK%" /F >nul 2>&1
)
schtasks /Create /TN "%KEEPALIVE_TASK%" /TR "\"%~dp0keepalive_task.bat\"" /SC MINUTE /MO 25 /F >nul
if %ERRORLEVEL% NEQ 0 (
    echo [警告] 保活任务注册失败,URP 会话可能超时,建议手动注册 keepalive_task.bat
) else (
    echo [OK] 保活任务已注册: 每 25 分钟 ping 一次 URP
)

REM ── 每月认证提醒：打开 aTrust/CAS 页面，由用户完成滑块验证 ──
set AUTH_TASK=TUST_Classroom_AuthReminder
schtasks /Query /TN "%AUTH_TASK%" >nul 2>&1
if %ERRORLEVEL% EQU 0 schtasks /Delete /TN "%AUTH_TASK%" /F >nul 2>&1
schtasks /Create /TN "%AUTH_TASK%" /TR "\"%~dp0open_auth_portal.bat\"" /SC MONTHLY /D 1 /ST 07:05 /F >nul
if %ERRORLEVEL% NEQ 0 (
    echo [警告] 每月认证提醒注册失败
) else (
    echo [OK] 每月认证提醒已注册: 每月 1 日 07:05
)

echo.
echo ═══════════════════════════════════════════
echo ✅ 安装完成!
echo    任务名:    %TASKNAME%
echo    触发频率:  每天 %RUN_TIME% + 开机补跑
echo    静默运行:  是(不弹黑窗)
echo    查看任务:  Win+R → taskschd.msc → 找 TUST_*
echo ═══════════════════════════════════════════
echo.
echo [下一步] 立刻触发一次(可选):
echo   schtasks /Run /TN "%TASKNAME%"
echo.
echo [卸载]
echo   双击 uninstall_scheduler.bat
echo ═══════════════════════════════════════════
pause
