@echo off
chcp 65001 >nul
cd /d "%~dp0..\backend"

where py >nul 2>nul
if errorlevel 1 (
    python -m app.reset_password %*
) else (
    py -m app.reset_password %*
)

echo.
pause
