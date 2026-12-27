@echo off
setlocal EnableExtensions
set "INSTALL_ROOT=%~dp0"
if "%INSTALL_ROOT:~-1%"=="\" set "INSTALL_ROOT=%INSTALL_ROOT:~0,-1%"

if exist "%INSTALL_ROOT%\portable.flag" (
  set "CYBER_LAB_DATA_DIR=%INSTALL_ROOT%\data"
) else (
  if "%CYBER_LAB_DATA_DIR%"=="" set "CYBER_LAB_DATA_DIR=%LOCALAPPDATA%\FS-Tech\Cyber-Lab"
)

set "REPO_ROOT=%INSTALL_ROOT%\app"
set "CYBER_LAB_INVENTORY_DIR=%CYBER_LAB_DATA_DIR%\inventory"
set "CYBER_LAB_DB_PATH=%CYBER_LAB_DATA_DIR%\inventory\inventory.db"
set "CYBER_LAB_ARTIFACTS_DIR=%CYBER_LAB_DATA_DIR%\artifacts"
set "CYBER_LAB_EDU_ROOT=%CYBER_LAB_DATA_DIR%\artifacts\edu"
set "CYBER_LAB_OTA_DIR=%CYBER_LAB_DATA_DIR%\ota"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"

echo ============================================================================
echo  Cyber-Lab v1.0.0-beta.1 - Headless Windows Server (FS-Tech)
echo  Data folder : %CYBER_LAB_DATA_DIR%
echo  Web UI      : http://127.0.0.1:5050  (pass --host 0.0.0.0 for LAN access)
echo ============================================================================
"%INSTALL_ROOT%\runtime\python\python.exe" -u "%INSTALL_ROOT%\app\inventory\app\windows_server.py" --auto-port %*
exit /b %ERRORLEVEL%
