@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Local Code Studio 0.9.0

if exist ".venv\Scripts\python.exe" goto run_app

echo Nie znaleziono .venv. Uruchamiam konfiguracje...
call SETUP.bat
if errorlevel 1 goto setup_failed
if not exist ".venv\Scripts\python.exe" goto missing_python

goto run_app

:run_app
echo Uruchamianie Local Code Studio...
".venv\Scripts\python.exe" -m app.main
if errorlevel 1 goto app_failed
exit /b 0

:setup_failed
echo [BLAD] Konfiguracja srodowiska nie powiodla sie.
pause
exit /b 1

:missing_python
echo [BLAD] Brak interpretera w .venv po konfiguracji.
pause
exit /b 1

:app_failed
echo.
echo Aplikacja zakonczyla sie bledem. Sprawdz data\logs\studio.log.
pause
exit /b 1
