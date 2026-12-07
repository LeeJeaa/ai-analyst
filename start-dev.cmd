@echo off
set REPO_ROOT=%~dp0

if not exist "%REPO_ROOT%.venv\Scripts\python.exe" goto bootstrap
if not exist "%REPO_ROOT%.env" goto bootstrap
if not exist "%REPO_ROOT%src\frontend\node_modules" goto bootstrap
if not exist "%REPO_ROOT%src\frontend\.env.local" goto bootstrap

powershell -ExecutionPolicy Bypass -File "%REPO_ROOT%scripts\dev-up.ps1" -PullModel
exit /b %ERRORLEVEL%
goto end

:bootstrap
powershell -ExecutionPolicy Bypass -File "%REPO_ROOT%scripts\bootstrap-dev.ps1" -PullModel
exit /b %ERRORLEVEL%

:end
