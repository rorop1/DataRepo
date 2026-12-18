@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
python "%~dp0viewer_tui.py" %*
if %errorlevel% neq 0 pause
