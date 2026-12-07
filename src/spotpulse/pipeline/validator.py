import math
from datetime import date

from src.spotpulse.utils.time_utils import expected_positions

# Sanity range in EUR/MWh. These are plausibility bounds to catch corrupt data,
# not the official market price limits.
MIN_PLAUSIBLE_PRICE = -1000.0
MAX_PLAUSIBLE_PRICE = 5000.0


class ValidationError(Exception):
    """The parsed prices are incomplete or implausible."""


def validate_prices(day: date, prices: dict[int, float]) -> None:
    """Raise ValidationError unless prices contain exactly one plausible value per slot."""
    total = expected_positions(day)
    expected = set(range(1, total + 1))
    actual = set(prices)

    missing = sorted(expected - actual)
    if missing:
        raise ValidationError(f"Missing positions for {day}: {_summarize(missing)}")

    unexpected = sorted(actual - expected)
    if unexpected:
        raise ValidationError(f"Unexpected positions for {day}: {_summarize(unexpected)}")

    for position in sorted(prices):
        price = prices[position]
        if not math.isfinite(price):
            raise ValidationError(f"Non-finite price at position {position}: {price}")
        if not MIN_PLAUSIBLE_PRICE <= price <= MAX_PLAUSIBLE_PRICE:
            raise ValidationError(
                f"Implausible price at position {position}: {price} EUR/MWh "
                f"(allowed {MIN_PLAUSIBLE_PRICE} to {MAX_PLAUSIBLE_PRICE})"
            )


def _summarize(positions: list[int], limit: int = 10) -> str:
    shown = ", ".join(str(p) for p in positions[:limit])
    return shown if len(positions) <= limit else f"{shown}, ... ({len(positions)} total)"