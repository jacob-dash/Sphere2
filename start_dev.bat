@echo off
REM Start all development services for AnimeTool
REM Run this with: start_dev.bat

echo Starting AnimeTool Development Environment...

REM Start Docker services (Redis, MariaDB, Repeater Bot)
echo Starting Docker containers...
docker compose up -d
timeout /t 3 /nobreak >nul

REM Start Django development server
start "Django Server" cmd /k "python manage.py runserver"

REM Wait a bit for Django to start
timeout /t 2 /nobreak >nul

REM Start Celery worker
start "Celery Worker" cmd /k "celery -A anime_site worker --loglevel=info --pool=solo"

REM Wait a bit
timeout /t 2 /nobreak >nul

REM Start Celery beat
start "Celery Beat" cmd /k "celery -A anime_site beat --loglevel=info"

REM Wait a bit
timeout /t 2 /nobreak >nul

REM Start Entity Log Server (Recon data ingestion)
start "Entity Log Server" cmd /k "python entityLogServer-django.py"

echo.
echo All services started!
echo Django:          http://localhost:8000
echo Recon Dashboard: http://localhost:8000/recon/
echo Entity Log Srv:  http://localhost:8001
echo Celery Worker:   Running in background
echo Celery Beat:     Running in background
echo Redis:           localhost:6379 (Docker)
echo MariaDB:         localhost:3306 (Docker)
echo Relay Client:    Running in Docker
echo.
echo Close each window to stop services
echo Run: docker compose down   (to stop Docker containers)
pause
