@echo off
cd /d "%~dp0"
title [DEBUG] Мониторинг каталога и цен (Streamlit)

rem Отладочный запуск с консолью. Для обычной работы используйте launch.vbs
rem или ярлык "Мониторинг цен.lnk".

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

echo [DEBUG] Запуск Streamlit с окном консоли...
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501
pause
