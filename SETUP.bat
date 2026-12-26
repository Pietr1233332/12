@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Local Code Studio - SETUP

echo ================================================
echo   LOCAL CODE STUDIO - konfiguracja srodowiska
echo ================================================
echo.

if exist ".venv\Scripts\python.exe" goto install_deps

where py >nul 2>nul
if errorlevel 1 goto no_python

echo Proba utworzenia .venv przez Python 3.11...
py -3.11 -m venv .venv
if not errorlevel 1 goto install_deps

echo Python 3.11 nie jest dostepny. Proba domyslnego Pythona...
py -3 -m venv .venv
if errorlevel 1 goto venv_failed

goto install_deps

:no_python
echo [BLAD] Nie znaleziono Python Launcher (py.exe).
echo Zainstaluj Python 3.11 i zaznacz opcje Python Launcher.
pause
exit /b 1

:venv_failed
echo [BLAD] Nie udalo sie utworzyc .venv.
echo Sprawdz instalacje Pythona poleceniem: py -0p
pause
exit /b 1

:install_deps
echo.
echo Aktualizacja pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed

echo.
echo Instalowanie zaleznosci Local Code Studio...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo.
echo [OK] Srodowisko gotowe.
echo Uruchom START.bat.
echo.
pause
exit /b 0

:failed
echo.
echo [BLAD] Instalacja nie powiodla sie. Sprawdz internet i komunikat powyzej.
pause
exit /b 1
