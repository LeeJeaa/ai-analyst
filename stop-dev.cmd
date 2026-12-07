@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0scripts\dev-down.ps1"
exit /b %ERRORLEVEL%
