@echo off
chcp 65001 >nul
cd /d "%~dp0"
call venv\Scripts\activate
echo Устанавливаю MiVOLO (torch и др., около 1 ГБ, 5-15 минут)...
pip install -r requirements_mivolo.txt
echo.
echo Проверка модели (при первом запуске скачает веса ~115 МБ):
python test_mivolo.py
pause
