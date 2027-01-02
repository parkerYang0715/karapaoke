@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_exe.ps1" %*
if errorlevel 1 (
    echo.
    echo Build failed. Press any key to exit...
    pause >nul
    exit /b 1
)
echo.
echo Press any key to close...
pause >nul
