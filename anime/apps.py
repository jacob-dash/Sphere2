from __future__ import annotations

import atexit
import logging
import threading
import time
import sys

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class AnimeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "anime"
    _scheduler_thread: threading.Thread | None = None
    _stop_scheduler = False

    def ready(self):
        if any(cmd in sys.argv for cmd in ("makemigrations", "migrate")):
            return
        if self._scheduler_thread is None:
            self._scheduler_thread = threading.Thread(
                target=self._run_scheduler, daemon=True
            )
            self._scheduler_thread.start()
            atexit.register(self._stop_scheduler_thread)

    @staticmethod
    def _run_scheduler():
        from anime.schedule import update_cache

        last_update = 0
        update_interval = 24 * 60 * 60

        logger.info("Starting anime cache scheduler")

        try:
            update_cache()
            last_update = time.time()
        except Exception as exc:
            logger.error(f"Failed to initial anime cache update: {exc}")

        while not AnimeConfig._stop_scheduler:
            time.sleep(60)

            if time.time() - last_update >= update_interval:
                try:
                    logger.info("Updating anime cache (scheduled)")
                    update_cache()
                    last_update = time.time()
                except Exception as exc:
                    logger.error(f"Failed to update anime cache: {exc}")

    @staticmethod
    def _stop_scheduler_thread():
        AnimeConfig._stop_scheduler = True
