#!/bin/bash
# Deployment script for starting multiple Gunicorn instances
# Save as deploy.sh and chmod +x deploy.sh

# Configuration
APP_DIR="/path/to/AnimeTool"
VENV_DIR="$APP_DIR/venv"
LOG_DIR="/var/log/gunicorn"
PID_DIR="/var/run/gunicorn"

# Create directories
mkdir -p $LOG_DIR
mkdir -p $PID_DIR

# Activate virtual environment
source $VENV_DIR/bin/activate

cd $APP_DIR

# Start 4 Gunicorn instances on different ports
for PORT in 8001 8002 8003 8004; do
    echo "Starting Gunicorn on port $PORT..."
    gunicorn anime_site.asgi:application \
        --bind 127.0.0.1:$PORT \
        --workers 4 \
        --worker-class uvicorn.workers.UvicornWorker \
        --max-requests 10000 \
        --max-requests-jitter 1000 \
        --timeout 30 \
        --keepalive 2 \
        --access-logfile $LOG_DIR/access_$PORT.log \
        --error-logfile $LOG_DIR/error_$PORT.log \
        --log-level info \
        --pid $PID_DIR/gunicorn_$PORT.pid \
        --daemon
done

# Start Celery worker
echo "Starting Celery worker..."
celery -A anime_site worker \
    --loglevel=info \
    --concurrency=4 \
    --logfile=$LOG_DIR/celery_worker.log \
    --pidfile=$PID_DIR/celery_worker.pid \
    --detach

# Start Celery beat
echo "Starting Celery beat..."
celery -A anime_site beat \
    --loglevel=info \
    --logfile=$LOG_DIR/celery_beat.log \
    --pidfile=$PID_DIR/celery_beat.pid \
    --detach

echo "Deployment complete!"
echo "Gunicorn instances: 4 (ports 8001-8004)"
echo "Celery worker: Running"
echo "Celery beat: Running"
