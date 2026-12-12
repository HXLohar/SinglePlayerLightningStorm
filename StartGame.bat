@echo off
setlocal
echo Starting Lightning Storm...
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating Python 3.13 environment...
    py -3.13 -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import webview" >nul 2>&1
if errorlevel 1 (
    echo Installing desktop dependencies. Internet is needed for this first setup.
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
echo Loading preferences and achievements...
".venv\Scripts\python.exe" -u -m lightning_storm %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Could not start Lightning Storm. Check Python 3.13 and Edge WebView2 Runtime.
pause
exit /b 1
