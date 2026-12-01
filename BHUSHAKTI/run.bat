@echo off
REM Command Prompt (cmd.exe) launcher. Double-click it, or run:  run.bat   from inside the BHUSHAKTI folder.
cd /d "%~dp0"
set "PY_RUN="

if not exist ".venv\Scripts\python.exe" call :makeVenv
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" --version >nul 2>nul
  if not errorlevel 1 set "PY_RUN=.venv\Scripts\python.exe"
)

if not defined PY_RUN (
  echo [BHUSHAKTI] Local .venv Python unavailable or blocked by policy; falling back to system Python...
  py -3 --version >nul 2>nul && set "PY_RUN=py -3"
)
if not defined PY_RUN (
  python --version >nul 2>nul && set "PY_RUN=python"
)
if not defined PY_RUN (
  echo Python 3.10 or newer was not found. Install Python from python.org, then run this launcher again.
  pause
  exit /b 1
)

echo [BHUSHAKTI] Using Python: %PY_RUN%
%PY_RUN% -c "import fastapi, uvicorn, httpx, pydantic, numpy, pandas, sklearn, xgboost, joblib" >nul 2>nul
if errorlevel 1 (
  echo [BHUSHAKTI] Installing required packages...
  %PY_RUN% -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [BHUSHAKTI] Package installation failed. Check internet connection or install requirements manually.
    pause
    exit /b 1
  )
)

if exist ".env" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do set "%%A=%%B"
)
if "%HOST%"=="" set HOST=127.0.0.1
if "%PORT%"=="" set PORT=8000
echo.
echo Starting BHUSHAKTI v3 on http://%HOST%:%PORT%   (Ctrl+C to stop)
%PY_RUN% -m uvicorn backend.app.main:app --host %HOST% --port %PORT%
if errorlevel 1 pause
exit /b 0

:makeVenv
setlocal EnableDelayedExpansion
set "PYTHON_CMD="
py -3 --version >nul 2>nul && set "PYTHON_CMD=py -3"
if not defined PYTHON_CMD (
  for /d %%D in ("%LocalAppData%\Programs\Python\Python*") do if exist "%%~fD\python.exe" set "PYTHON_CMD="%%~fD\python.exe""
)
if defined PYTHON_CMD (
  !PYTHON_CMD! -m venv .venv >nul 2>nul
)
endlocal & exit /b 0
