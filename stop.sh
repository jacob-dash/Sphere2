#!/bin/bash
# Stop all services
# Save as stop.sh and chmod +x stop.sh

PID_DIR="/var/run/gunicorn"

# Stop Gunicorn instances
for PORT in 8001 8002 8003 8004; do
    if [ -f $PID_DIR/gunicorn_$PORT.pid ]; then
        echo "Stopping Gunicorn on port $PORT..."
        kill $(cat $PID_DIR/gunicorn_$PORT.pid)
        rm $PID_DIR/gunicorn_$PORT.pid
    fi
done

# Stop Celery worker
if [ -f $PID_DIR/celery_worker.pid ]; then
    echo "Stopping Celery worker..."
    kill $(cat $PID_DIR/celery_worker.pid)
    rm $PID_DIR/celery_worker.pid
fi

# Stop Celery beat
if [ -f $PID_DIR/celery_beat.pid ]; then
    echo "Stopping Celery beat..."
    kill $(cat $PID_DIR/celery_beat.pid)
    rm $PID_DIR/celery_beat.pid
fi

echo "All services stopped"
