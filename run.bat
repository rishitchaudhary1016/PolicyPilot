@echo off
REM ============================================================
REM  PolicyPilot - one-click start on Windows (no Docker needed)
REM  Usage:  run.bat          start the app
REM          run.bat build    rebuild the React frontend first
REM          run.bat test     run the automated tests
REM ============================================================
setlocal
cd /d "%~dp0"

REM --- 1. Python environment -------------------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python environment .venv ...
    py -3 -m venv .venv 2>nul || python -m venv .venv
)
echo [1/4] Installing Python packages (first time takes a minute) ...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r backend\requirements-dev.txt
if errorlevel 1 ( echo Python package install failed. & pause & exit /b 1 )

if /I "%1"=="test" (
    cd backend
    "..\.venv\Scripts\python.exe" -m pytest -v
    pause
    exit /b
)

REM --- 2. React frontend -----------------------------------------------
where npm >nul 2>nul || set "PATH=C:\Program Files\nodejs;%PATH%"
set NEEDBUILD=0
if not exist "frontend\dist\index.html" set NEEDBUILD=1
if /I "%1"=="build" set NEEDBUILD=1
if "%NEEDBUILD%"=="1" (
    echo [2/4] Building the React frontend ...
    pushd frontend
    call npm install --no-fund --no-audit
    call npm run build
    popd
) else (
    echo [2/4] Frontend already built - use "run.bat build" to rebuild.
)

REM --- 3. Settings ----------------------------------------------------------
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [3/4] Created .env from .env.example - add GEMINI_API_KEY there for real AI answers.
) else (
    echo [3/4] Using settings from .env
)

REM --- 4. Start ---------------------------------------------------------------
echo [4/4] Starting PolicyPilot on http://localhost:8000  (Ctrl+C to stop)
cd backend
"..\.venv\Scripts\python.exe" -m app.seed
start "" http://localhost:8000
"..\.venv\Scripts\python.exe" -m uvicorn app.main:app --port 8000
