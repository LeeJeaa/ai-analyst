@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0scripts\bootstrap-dev.ps1" -PullModel
exit /b %ERRORLEVEL%
