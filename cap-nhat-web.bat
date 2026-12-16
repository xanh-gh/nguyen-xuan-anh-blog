@echo off
chcp 65001 >nul
echo === Dang nhap cac file Word (.docx) trong thu muc docx_inbox ===
python scripts\import_docx.py
echo.
echo === Dang tao lai trang web tinh trong thu muc dist ===
python scripts\build.py
echo.
echo Hoan tat! Ban co the mo file dist\index.html hoac chay xem-thu-web.bat de kiem tra.
pause
