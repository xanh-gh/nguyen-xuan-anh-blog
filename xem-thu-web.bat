@echo off
chcp 65001 >nul
python scripts\build.py
echo.
echo Dang mo may chu xem thu tai http://localhost:8000 (Nhan Ctrl+C de dung)
start http://localhost:8000
python -m http.server 8000 --directory dist
