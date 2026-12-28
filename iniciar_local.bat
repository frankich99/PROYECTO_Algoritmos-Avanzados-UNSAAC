@echo off
chcp 65001 > nul
setlocal EnableDelayedExpansion
title Rutas Mínimas Cusco - Launcher
cd /d "%~dp0"

echo ============================================================
echo   Iniciando Rutas Mínimas en Cusco (Backend + Frontend)
echo ============================================================
echo.

set "PYTHON_CMD="
if exist ".\.venv\Scripts\python.exe" (
    ".\.venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
    if not errorlevel 1 set "PYTHON_CMD=".\.venv\Scripts\python.exe""
)
if not defined PYTHON_CMD (
    py -3.12 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
    if not errorlevel 1 set "PYTHON_CMD=py -3.12"
)
if not defined PYTHON_CMD (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
    if not errorlevel 1 set "PYTHON_CMD=python"
)
if not defined PYTHON_CMD (
    echo [ERROR] No se encontró una instalación funcional de Python 3.12+.
    echo Cree el entorno virtual con: py -3.12 -m venv .venv
    echo Luego instale dependencias: .\.venv\Scripts\python.exe -m pip install -r python\requirements-runtime.txt
    exit /b 1
)

rem Elige el primer puerto libre desde 8000 para no chocar con otros servicios.
set "BACKEND_PORT=8000"
for /f %%P in ('powershell -NoProfile -Command "$p=8000; while (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue) { $p++ }; Write-Output $p"') do set "BACKEND_PORT=%%P"

echo [1/2] Iniciando backend FastAPI en http://127.0.0.1:!BACKEND_PORT! con !PYTHON_CMD! ...
start "Backend - FastAPI Uvicorn (Puerto !BACKEND_PORT!)" cmd /k "!PYTHON_CMD! -m uvicorn web_api:app --app-dir python --host 127.0.0.1 --port !BACKEND_PORT!"

echo Esperando a que el backend responda en /api/v1/health ...
powershell -NoProfile -Command "$u='http://127.0.0.1:!BACKEND_PORT!/api/v1/health'; for($i=0;$i -lt 40;$i++){ try { Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 1 | Out-Null; exit 0 } catch { Start-Sleep -Milliseconds 750 } }; exit 1"
if errorlevel 1 echo Aviso: el backend aun no responde; el frontend mostrara un reintento.

echo [2/2] Iniciando frontend Vite (proxy hacia el puerto !BACKEND_PORT!) ...
start "Frontend - Vite Dev" cmd /k "set ROUTES_API_URL=http://127.0.0.1:!BACKEND_PORT!&& cd web && npm run dev"

echo.
echo Servidores en ejecución:
echo   - Backend:  http://127.0.0.1:!BACKEND_PORT!/docs
echo   - Frontend: http://127.0.0.1:5173/  (Vite muestra otro puerto si 5173 está ocupado)
echo.
echo Para detenerlos, simplemente cierra las dos ventanas que se abrieron.
endlocal
