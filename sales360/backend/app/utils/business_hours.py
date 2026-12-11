"""Business-hours arithmetic for SLA targets.

Inputs/outputs are naive UTC datetimes (the storage convention). Calculation happens
in the organization's timezone using its working days and daily start/end times.
"""
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

SLA_TARGETS_HOURS = {
    # priority: (response hours, resolution hours) - business hours
    "critical": (1, 4),
    "high": (2, 8),
    "medium": (4, 16),
    "low": (8, 40),
}


@dataclass(frozen=True)
class BusinessCalendar:
    tz: str = "UTC"
    start: time = time(9, 0)
    end: time = time(18, 0)
    working_days: frozenset = frozenset({0, 1, 2, 3, 4})

    @classmethod
    def from_strings(cls, tz: str, start: str, end: str, working_days: str) -> "BusinessCalendar":
        sh, sm = (int(x) for x in start.split(":"))
        eh, em = (int(x) for x in end.split(":"))
        days = frozenset(int(d) for d in working_days.split(",") if d.strip() != "")
        if not days:
            raise ValueError("At least one working day is required.")
        if (eh, em) <= (sh, sm):
            raise ValueError("Business day end must be after start.")
        ZoneInfo(tz)  # validate
        return cls(tz, time(sh, sm), time(eh, em), days)


def _to_local(dt_utc_naive: datetime, tz: ZoneInfo) -> datetime:
    return dt_utc_naive.replace(tzinfo=timezone.utc).astimezone(tz)


def _to_utc_naive(dt_local: datetime) -> datetime:
    return dt_local.astimezone(timezone.utc).replace(tzinfo=None)


def add_business_hours(start_utc: datetime, hours: float, cal: BusinessCalendar) -> datetime:
    tz = ZoneInfo(cal.tz)
    current = _to_local(start_utc, tz)
    remaining = timedelta(hours=hours)
    for _ in range(3660):  # hard stop ~10 years of days
        day_start = current.replace(hour=cal.start.hour, minute=cal.start.minute, second=0, microsecond=0)
        day_end = current.replace(hour=cal.end.hour, minute=cal.end.minute, second=0, microsecond=0)
        if current.weekday() not in cal.working_days or current >= day_end:
            nxt = (current + timedelta(days=1)).replace(hour=cal.start.hour, minute=cal.start.minute,
                                                        second=0, microsecond=0)
            current = nxt
            continue
        if current < day_start:
            current = day_start
        available = day_end - current
        if remaining <= available:
            return _to_utc_naive(current + remaining)
        remaining -= available
        current = day_end
    raise ValueError("Unable to compute business hours target.")


def business_hours_between(start_utc: datetime, end_utc: datetime, cal: BusinessCalendar) -> float:
    if end_utc <= start_utc:
        return 0.0
    tz = ZoneInfo(cal.tz)
    cur = _to_local(start_utc, tz)
    end = _to_local(end_utc, tz)
    total = timedelta()
    while cur < end:
        day_start = cur.replace(hour=cal.start.hour, minute=cal.start.minute, second=0, microsecond=0)
        day_end = cur.replace(hour=cal.end.hour, minute=cal.end.minute, second=0, microsecond=0)
        if cur.weekday() in cal.working_days:
            lo = max(cur, day_start)
            hi = min(end, day_end)
            if hi > lo:
                total += hi - lo
        cur = (cur + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return total.total_seconds() / 3600
