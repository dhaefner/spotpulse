from dataclasses import dataclass
from datetime import date, datetime

from src.spotpulse.utils.time_utils import position_to_local

SLOTS_PER_HOUR = 4

HIGH_PRICE_THRESHOLD = 200.0


@dataclass(frozen=True)
class SlotInfo:
    position: int
    start: datetime  # market time
    price: float


@dataclass(frozen=True)
class DayStats:
    delivery_date: date
    slot_count: int
    average: float
    minimum: SlotInfo
    maximum: SlotInfo
    cheapest_hour_start: datetime  # market time, start of the cheapest 4 consecutive slots
    cheapest_hour_average: float
    negative_slots: int


def enrich(day: date, prices: dict[int, float]) -> DayStats:
    """Compute daily key figures. Expects prices that passed validate_prices()."""
    positions = sorted(prices)
    values = [prices[p] for p in positions]
    if len(values) < SLOTS_PER_HOUR:
        raise ValueError("Not enough slots to compute statistics")

    # min()/max() return the first occurrence on ties, i.e. the earliest slot
    min_position = min(positions, key=prices.__getitem__)
    max_position = max(positions, key=prices.__getitem__)

    window_sums = [
        sum(values[i : i + SLOTS_PER_HOUR])
        for i in range(len(values) - SLOTS_PER_HOUR + 1)
    ]
    best = min(range(len(window_sums)), key=window_sums.__getitem__)

    return DayStats(
        delivery_date=day,
        slot_count=len(values),
        average=sum(values) / len(values),
        minimum=_slot(day, min_position, prices),
        maximum=_slot(day, max_position, prices),
        cheapest_hour_start=position_to_local(day, positions[best]),
        cheapest_hour_average=window_sums[best] / SLOTS_PER_HOUR,
        negative_slots=sum(1 for v in values if v < 0),
    )

def slots_above(day: date, prices: dict[int, float], threshold: float) -> list[SlotInfo]:
    """All slots with a price strictly above the threshold, in chronological order."""
    return [
        _slot(day, position, prices)
        for position in sorted(prices)
        if prices[position] > threshold
    ]

def _slot(day: date, position: int, prices: dict[int, float]) -> SlotInfo:
    return SlotInfo(
        position=position,
        start=position_to_local(day, position),
        price=prices[position],
    )