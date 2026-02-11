"""
Celery configuration for asynchronous task processing.
"""
import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "anime_site.settings")

app = Celery("anime_site")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


# Periodic tasks
app.conf.beat_schedule = {
    "update-anime-cache-daily": {
        "task": "anime.tasks.update_anime_cache_task",
        "schedule": crontab(hour=2, minute=0),  # Run at 2 AM daily
    },
    "cleanup-cache-weekly": {
        "task": "anime.tasks.cleanup_cache_task",
        "schedule": crontab(hour=3, minute=0, day_of_week=0),  # Sunday 3 AM
    },
    "warm-popular-caches": {
        "task": "anime.tasks.warm_popular_caches_task",
        "schedule": crontab(minute="*/30"),  # Every 30 minutes
    },
}


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
