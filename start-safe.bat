@echo off
setlocal
rem One launch only: Qt software rendering, no photonic WebEngine background.
set "GIGAFORGE_SAFE_GRAPHICS=1"
call "%~dp0start.bat"
exit /b %errorlevel%
