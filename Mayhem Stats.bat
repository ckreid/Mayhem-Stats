@echo off
rem Double-click to save new games, update the stats and open the dashboard.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py run.py %*
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python 3.8 or newer is needed: https://www.python.org/downloads/
        echo Tick "Add python.exe to PATH" when installing, then try again.
    ) else (
        python run.py %*
    )
)
echo.
pause
