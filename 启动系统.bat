@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [错误] 找不到虚拟环境 .venv，请先运行 scripts\install_deps.py 或重新创建虚拟环境。
  pause
  exit /b 1
)
echo 正在启动粮仓三维可视化管理系统...
start "GrainSystem" /min ".venv\Scripts\python.exe" -m flask --app run:app run --host 127.0.0.1 --port 5000 --no-reload
timeout /t 4 /nobreak >nul
echo 正在打开浏览器...
start "" "http://127.0.0.1:5000/login"
echo.
echo 登录账号：admin / admin123    （运维员 operator1 / oper123，浏览员 viewer1 / view123）
echo 三维监控：http://127.0.0.1:5000/viewer
echo 关闭本窗口不会停止服务；如需停止请运行 停止系统.bat
pause
