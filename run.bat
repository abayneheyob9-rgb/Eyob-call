@echo off
cd /d "%~dp0"
"%CD%\.venv\Scripts\python.exe" -m eyob_call
if errorlevel 1 pause
