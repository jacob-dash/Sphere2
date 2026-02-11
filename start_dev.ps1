# Start all development services for AnimeTool
# Run this with: .\start_dev.ps1

Write-Host "Starting AnimeTool Development Environment..." -ForegroundColor Green

# Start Docker services (Redis, MariaDB, Repeater Bot)
Write-Host "Starting Docker containers..." -ForegroundColor Cyan
docker compose up -d
Start-Sleep -Seconds 3

# Start Django development server
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PSScriptRoot'; python manage.py runserver" -WindowStyle Normal

# Wait a bit for Django to start
Start-Sleep -Seconds 2

# Start Celery worker
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PSScriptRoot'; celery -A anime_site worker --loglevel=info --pool=solo" -WindowStyle Normal

# Wait a bit
Start-Sleep -Seconds 2

# Start Celery beat
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PSScriptRoot'; celery -A anime_site beat --loglevel=info" -WindowStyle Normal

# Wait a bit
Start-Sleep -Seconds 2

# Start Entity Log Server (Recon data ingestion)
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PSScriptRoot'; python entityLogServer-django.py" -WindowStyle Normal

Write-Host "`nAll services started!" -ForegroundColor Green
Write-Host "Django:          http://localhost:8000" -ForegroundColor Cyan
Write-Host "Recon Dashboard: http://localhost:8000/recon/" -ForegroundColor Cyan
Write-Host "Entity Log Srv:  http://localhost:8001" -ForegroundColor Cyan
Write-Host "Celery Worker:   Running in background" -ForegroundColor Cyan
Write-Host "Celery Beat:     Running in background" -ForegroundColor Cyan
Write-Host "Redis:           localhost:6379 (Docker)" -ForegroundColor Cyan
Write-Host "MariaDB:         localhost:3306 (Docker)" -ForegroundColor Cyan
Write-Host "Relay Client:    Running in Docker" -ForegroundColor Cyan
Write-Host "`nPress Ctrl+C in each window to stop services" -ForegroundColor Yellow
