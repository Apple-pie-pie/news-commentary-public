from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler


class SchedulerService:
    def __init__(self) -> None:
        self.scheduler = BackgroundScheduler()

    def register_daily_job(self, func, hour: int = 0, minute: int = 30) -> None:
        self.scheduler.add_job(func, "cron", hour=hour, minute=minute, id="daily_pipeline", replace_existing=True)

    def start(self) -> None:
        if not self.scheduler.running:
            self.scheduler.start()

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
