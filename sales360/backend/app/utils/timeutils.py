"""All datetimes are stored as *naive UTC* in the database (portable across SQLite/PostgreSQL)."""
from datetime import date, datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def today() -> date:
    return utcnow().date()
