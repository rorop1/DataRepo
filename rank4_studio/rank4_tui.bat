@echo off
setlocal
chcp 65001 >nul
cd /d "C:\Workspace\rank4_studio"
python "C:\Workspace\rank4_studio\rank4_tui.py" %*
if %errorlevel% neq 0 pause
