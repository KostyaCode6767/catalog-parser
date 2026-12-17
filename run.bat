@echo off
cd /d "%~dp0"
title Парсер каталога книг

if not exist ".venv\Scripts\python.exe" (
    echo [Ошибка] Виртуальное окружение .venv не найдено.
    echo.
    echo Сначала установите зависимости, выполнив в терминале:
    echo   python -m venv .venv
    echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" main.py %*
echo.
pause
