@echo off
rem Starts the Odisha Rooftop Solar Explorer (Streamlit) and opens it in the browser.
rem Double-click to run. Close this window or press Ctrl+C to stop the server.
setlocal
cd /d "%~dp0"
set PORT=8501
set URL=http://localhost:%PORT%

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Create it first:
    echo     python -m venv .venv
    echo     .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

netstat -ano | findstr ":%PORT% " | findstr LISTENING >nul
if %errorlevel%==0 (
    echo Server is already running on port %PORT%.
    echo.
    echo   URL: %URL%
    start "" %URL%
    timeout /t 5 >nul
    exit /b 0
)

echo Starting Odisha Rooftop Solar Explorer...
echo.
echo   URL: %URL%
echo.
rem Open the browser a few seconds after the server starts.
start "" /min cmd /c "ping -n 5 127.0.0.1 >nul & start %URL%"

".venv\Scripts\python.exe" -m streamlit run app\streamlit_app.py --server.port %PORT% --server.headless true
pause
