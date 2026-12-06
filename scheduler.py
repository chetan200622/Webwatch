"""Singleton APScheduler background job for periodic website health checks."""

import atexit
import threading

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from monitor import check_all_monitors

CHECK_INTERVAL_SECONDS = 60

_scheduler = None
_scheduler_lock = threading.Lock()


def start_scheduler(db_path):
    """Start the background monitoring scheduler once per process."""
    global _scheduler
    with _scheduler_lock:
        if _scheduler is not None and _scheduler.running:
            return _scheduler

        scheduler = BackgroundScheduler(daemon=True)
        scheduler.add_job(
            func=check_all_monitors,
            args=[db_path],
            trigger=IntervalTrigger(seconds=CHECK_INTERVAL_SECONDS),
            id="webwatch_health_checks",
            name="WebWatch 60-second Health Check",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
        _scheduler = scheduler
        atexit.register(stop_scheduler)
        return _scheduler


def stop_scheduler():
    """Shut down the background scheduler cleanly if running."""
    global _scheduler
    with _scheduler_lock:
        if _scheduler is not None and _scheduler.running:
            _scheduler.shutdown(wait=False)
        _scheduler = None


def is_scheduler_running():
    """Return True if the background scheduler is currently active."""
    return _scheduler is not None and _scheduler.running
