@echo off
set SETTINGS=%1
if "%SETTINGS%"=="" set SETTINGS=config.settings.dev_sqlite
"%~dp0venv\Scripts\python.exe" "%~dp0manage.py" runserver --settings=%SETTINGS%
