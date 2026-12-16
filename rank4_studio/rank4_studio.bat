@echo off
setlocal
chcp 65001 >nul
cd /d "C:\Workspace\rank4_studio"
where pythonw >nul 2>&1
if %errorlevel% equ 0 (
    start "" pythonw "C:\Workspace\rank4_studio\rank4_desktop.py" %*
) else (
    python "C:\Workspace\rank4_studio\rank4_desktop.py" %*
    if %errorlevel% neq 0 pause
)
