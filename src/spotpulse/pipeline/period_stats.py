from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache

from src.spotpulse.repositories.price_repository import PriceRepository
from src.spotpulse.utils.time_utils import MARKET_TZ, SLOT, day_bounds_utc

# The workweek window runs from Monday 06:00 to Saturday 06:00 (market time).
WORKWEEK_CUTOFF_HOUR = 6
MONDAY, FRIDAY, SATURDAY, SUNDAY = 0, 4, 5, 6

@dataclass(frozen=True)
class PeriodStats:
    delivery_date: date
    month_average: float | None
    month_days_covered: int
    month_days_total: int
    year_average: float | None
    year_days_covered: int
    year_days_total: int
    workdays_average_year: float | None
    workdays_slot_count: int

def compute_period_stats(repo: PriceRepository, day: date) -> PeriodStats:
    """
    Average prices of the moth and year containing `day`, up to and including `day`.

    Every 15-minute slot counts equally. Only stored data is used, so the
    *_days_covered fields show whether the period is complete.
    """
    month_start = day.replace(day=1)
    year_stat = day.replace(month=1, day=1)

    year_sum = month_sum = workday_sum = 0.0
    year_count = month_count = workday_count = 0
    year_dates: set[date] = set()
    month_dates: set[date] = set()

    for delivery_date, position, price in repo.get_slots_between(year_stat, day):
        year_sum += price
        year_count += 1
        year_dates.add(delivery_date)

        if delivery_date >= month_start:
            month_sum += price
            month_count += 1
            month_dates.add(delivery_date)

        if _is_workweek_slot(delivery_date, position):
            workday_sum += price
            workday_count += 1

    return PeriodStats(
        delivery_date=day,
        month_average=_average(month_sum, month_count),
        month_days_covered=len(month_dates),
        month_days_total=day.day,
        year_average=_average(year_sum, year_count),
        year_days_covered=len(year_dates),
        year_days_total=day.timetuple().tm_yday,
        workdays_average_year=_average(workday_sum, workday_count),
        workdays_slot_count=workday_count,
    )

def _is_workweek_slot(day: date, position: int) -> bool:
    """
    True if the slot lies between Monday 06:00 and Saturday 06:00 (market time).
    """
    weekday = day.weekday()
    if MONDAY < weekday <= FRIDAY:
        return True
    if weekday == SUNDAY:
        return False
    hour = _local_hour(day, position)
    if weekday == MONDAY:
        return hour >= WORKWEEK_CUTOFF_HOUR
    return hour < WORKWEEK_CUTOFF_HOUR

@lru_cache(maxsize=400)
def _day_start_uts(day: date) -> datetime:
    return day_bounds_utc(day)[0]

def _local_hour(day: date, position: int) -> int:
    slot_start = _day_start_uts(day) + (position -1) * SLOT
    return slot_start.astimezone(MARKET_TZ).hour

def _average(total: float, count: int) -> float | None:
    return total / count if count else None