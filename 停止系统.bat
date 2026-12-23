@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
set FOUND=0
for /f "tokens=5" %%a in ('netstat -ano ^| findstr "127.0.0.1:5000" ^| findstr "LISTENING"') do (
  taskkill /F /PID %%a >nul 2>nul
  set FOUND=1
)
if !FOUND!==1 (
  echo 已停止运行在 127.0.0.1:5000 的系统服务。
) else (
  echo 未发现正在运行的系统服务。
)
pause
