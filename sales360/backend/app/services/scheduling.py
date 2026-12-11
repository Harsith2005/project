"""Organization-local time helpers and the periodic background jobs.

Jobs are idempotent: they can run every few minutes (APScheduler) or be triggered
manually from Settings -> System jobs. Duplicate notifications are prevented by
event keys (see services/notifications.py).
"""
import logging
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import Organization
from app.utils.business_hours import BusinessCalendar

logger = logging.getLogger("sales360.jobs")


def org_now_local(org: Organization) -> datetime:
    return datetime.now(timezone.utc).astimezone(ZoneInfo(org.timezone)).replace(tzinfo=None)


def org_today(db: Session, org_id: int) -> date:
    org = db.get(Organization, org_id)
    return org_now_local(org).date()


def org_calendar(org: Organization) -> BusinessCalendar:
    return BusinessCalendar.from_strings(org.timezone, org.business_day_start, org.business_day_end,
                                         org.working_days)


def run_all_jobs(db: Session, org_id: int | None = None) -> dict:
    # Local imports avoid circular dependencies between services.
    from app.services import jobs
    orgs = db.query(Organization).filter(Organization.is_active.is_(True))
    if org_id:
        orgs = orgs.filter(Organization.id == org_id)
    summary: dict[str, int] = {}
    for org in orgs.all():
        for name, fn in jobs.JOBS:
            try:
                n = fn(db, org)
                db.commit()
                summary[name] = summary.get(name, 0) + (n or 0)
            except Exception:  # keep other jobs running, never crash the scheduler
                db.rollback()
                logger.exception("Job %s failed for org %s", name, org.id)
    return summary


_scheduler = None


def start_scheduler(session_factory, interval_minutes: int) -> None:
    global _scheduler
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError:  # pragma: no cover
        logger.warning("APScheduler not installed; background jobs disabled.")
        return

    def tick():
        db = session_factory()
        try:
            result = run_all_jobs(db)
            if any(result.values()):
                logger.info("Background jobs: %s", result)
        finally:
            db.close()

    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(tick, "interval", minutes=interval_minutes, id="sales360-jobs", max_instances=1,
                       coalesce=True, next_run_time=datetime.now(timezone.utc) + timedelta(seconds=20))
    _scheduler.start()
    logger.info("Background scheduler started (every %s min)", interval_minutes)


def stop_scheduler() -> None:
    if _scheduler:
        _scheduler.shutdown(wait=False)
