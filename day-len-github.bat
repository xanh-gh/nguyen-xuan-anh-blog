@echo off
chcp 65001 >nul
echo === Dang kiem tra thay doi va day len GitHub ===
git add .
git commit -m "Cap nhat noi dung website"
git push -u origin main
echo.
echo Neu thanh cong, GitHub Pages se tu dong cap nhat sau khoang 1 phut.
pause
