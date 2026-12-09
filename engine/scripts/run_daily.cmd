@echo off
cd /d "%~dp0..\.."
if not exist var\logs mkdir var\logs
echo ==== %date% %time% run.py %* >> var\logs\runner.log
python engine\run.py %* >> var\logs\runner.log 2>&1
exit /b %errorlevel%
