@echo off
echo ============================================
echo Rebuild và Restart Face-Python Docker
echo ============================================
echo.

cd /d %~dp0

echo [1/4] Dang dung container hien tai...
docker-compose down

echo.
echo [2/4] Dang rebuild image voi code moi...
docker-compose build

echo.
echo [3/4] Dang khoi dong container...
docker-compose up -d

echo.
echo [4/4] Dang kiem tra trang thai...
timeout /t 3 /nobreak >nul
docker-compose ps

echo.
echo ============================================
echo Hoan thanh!
echo ============================================
echo.
echo De xem log:
echo   docker-compose logs -f face-python
echo.
echo De kiem tra API:
echo   curl http://localhost:5000/
echo.
pause

