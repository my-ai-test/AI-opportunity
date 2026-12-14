from __future__ import annotations

import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.database import Database

logger = logging.getLogger(__name__)


class ReportScheduler:
    """Manages periodic background execution of the Dual-Agent pipeline in server mode."""

    JOB_ID = "periodic_ai_opportunity_radar"

    def __init__(self, db: Database) -> None:
        self.db = db
        self.scheduler = AsyncIOScheduler()
        self._started = False

    def start_or_reload(self) -> None:
        settings = self.db.get_raw_settings()
        if not self._started:
            self.scheduler.start()
            self._started = True

        if self.scheduler.get_job(self.JOB_ID):
            self.scheduler.remove_job(self.JOB_ID)

        if not settings.get("enable_scheduler", True):
            logger.info("Periodic scheduler is disabled by configuration.")
            return

        cron_expr = str(settings.get("schedule_cron") or "30 8 * * *").strip()
        tz = str(settings.get("schedule_timezone") or "Asia/Shanghai").strip()

        try:
            trigger = CronTrigger.from_crontab(cron_expr, timezone=tz)
        except Exception as exc:
            logger.warning("Invalid cron '%s' (%s), falling back to '30 8 * * *': %s", cron_expr, tz, exc)
            trigger = CronTrigger.from_crontab("30 8 * * *", timezone="Asia/Shanghai")

        self.scheduler.add_job(
            self._scheduled_run,
            trigger=trigger,
            id=self.JOB_ID,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        logger.info("Scheduled Dual-Agent Radar with cron='%s' timezone='%s'", cron_expr, tz)

    async def _scheduled_run(self) -> None:
        logger.info("Starting scheduled Dual-Agent Radar run...")
        orchestrator = DualAgentOrchestrator(self.db)
        await orchestrator.execute_pipeline(
            period_type="daily",
            send_notifications=True,
            export_static=True,
        )

    def shutdown(self) -> None:
        if self._started:
            self.scheduler.shutdown(wait=False)
            self._started = False
