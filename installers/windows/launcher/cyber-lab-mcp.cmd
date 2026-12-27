@echo off
setlocal EnableExtensions
set "INSTALL_ROOT=%~dp0"
if "%INSTALL_ROOT:~-1%"=="\" set "INSTALL_ROOT=%INSTALL_ROOT:~0,-1%"

if "%REPO_ROOT%"=="" set "REPO_ROOT=%INSTALL_ROOT%\app"
set "NODE_EXE=%INSTALL_ROOT%\runtime\node\node.exe"
if not exist "%NODE_EXE%" set "NODE_EXE=node.exe"

"%NODE_EXE%" "%INSTALL_ROOT%\app\mcp-server\cyber-lab-mcp.cjs" %*
exit /b %ERRORLEVEL%
