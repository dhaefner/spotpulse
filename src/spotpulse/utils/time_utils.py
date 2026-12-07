from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

MARKET_TZ = ZoneInfo("Europe/Berlin")
UTC = timezone.utc
SLOT = timedelta(minutes=15)

def day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """
    Start (inclusive) and end (exculisve) of the delivery day in UTC.

    The delivery day runs from 00:00 to 24:00 market time, i.e., in the summer from
    22:00 UTC (the previous day) to 22:00 UTC, and in the winter from
    23:00 to 23:00 UTC
    """
    start = datetime(day.year, day.month, day.day, tzinfo=MARKET_TZ)
    next_day = day + timedelta(days=1)
    end = datetime(next_day.year, next_day.month, next_day.day, tzinfo=MARKET_TZ)
    return start.astimezone(UTC), end.astimezone(UTC)

def expected_positions(day: date) -> int:
    """Number of 15-minute slots: 96 (regular), 92 (spring), 100 (fall)"""
    start, end = day_bounds_utc(day)
    return (end - start) // SLOT

def position_to_utc(day: date, position: int) -> datetime:
    """Start time (UTC) of a slot. The position is 1-based, as in ENTSO-E"""
    total = expected_positions(day)
    if not 1 <= position <= total:
        raise ValueError(f"Position {position} not valid for {day} (1..{total}")
    start, _ = day_bounds_utc(day)
    return start + (position - 1) * SLOT

def position_to_local(day: date, position: int) -> datetime:
    """Start time of a slot in market time (for charts and emails)"""
    return position_to_utc(day, position).astimezone(MARKET_TZ)

def entsoe_period(day: date) -> tuple[str, str]:
    "periodStart/periodEnd in ENTSO-E-format yyyyMMddHHmm (UTC)."
    start, end = day_bounds_utc(day)
    fmt = "%Y%m%d%H%M"
    return start.strftime(fmt), end.strftime(fmt)

def market_today(now: datetime | None = None) -> date:
    """Current date in local time (no UTC, otherwise the day would be incorrect at midnight)."""
    now = now or datetime.now(UTC)
    return now.astimezone(MARKET_TZ).date()

def next_delivery_date(now: datetime | None = None) -> date:
    """Day-ahead prices apply for the following day."""
    return market_today(now) + timedelta(days=1)