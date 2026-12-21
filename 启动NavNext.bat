@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY=C:\Users\24426\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"

echo.
echo   NavNext（下一站导航）— 个人网址收藏与导航管理平台
echo   正在启动前后端，请稍候...
echo.

"%PY%" main.py

echo.
echo   服务已停止。按任意键关闭窗口。
pause >nul
