import logging
from datetime import date

from flask import Blueprint, Response, jsonify, request

from src.spotpulse.core.database import SessionLocal
from src.spotpulse.pipeline.enricher import SlotInfo, enrich
from src.spotpulse.pipeline.period_stats import compute_period_stats
from src.spotpulse.pipeline.validator import ValidationError, validate_prices
from src.spotpulse.repositories.price_repository import PriceRepository
from src.spotpulse.utils.time_utils import MARKET_TZ, position_to_local

logger = logging.getLogger(__name__)

bp = Blueprint("data", __name__)

UNIT = "EUR/MWh"


@bp.get("/data")
def get_data() -> Response | tuple[Response, int]:
    """Prices and key figures of one delivery day.

    Query parameter `date` (YYYY-MM-DD) selects the day. Without it, the latest
    delivery day stored in the database is returned.
    """
    day: date | None = None
    raw_day = request.args.get("date")
    if raw_day is not None:
        try:
            day = date.fromisoformat(raw_day)
        except ValueError:
            return _error(400, "Invalid date, expected format YYYY-MM-DD")

    with SessionLocal() as db:
        repo = PriceRepository(db)
        if day is None:
            day = repo.latest_delivery_date()
            if day is None:
                return _error(404, "No prices stored")

        rows = repo.get_by_date(day)
        if not rows:
            return _error(404, f"No prices stored for {day.isoformat()}")

        prices = {row.position: row.price for row in rows}
        try:
            validate_prices(day, prices)
        except ValidationError:
            logger.exception("Stored prices for %s are invalid", day)
            return _error(500, f"Stored prices for {day.isoformat()} are incomplete")

        stats = enrich(day, prices)
        period = compute_period_stats(repo, day)

    return jsonify(
        {
            "delivery_date": day.isoformat(),
            "unit": UNIT,
            "timezone": MARKET_TZ.key,
            "slot_count": stats.slot_count,
            "prices": [
                {
                    "position": position,
                    "start": position_to_local(day, position).isoformat(),
                    "price": prices[position],
                }
                for position in sorted(prices)
            ],
            "stats": {
                "average": _round(stats.average),
                "minimum": _slot_json(stats.minimum),
                "maximum": _slot_json(stats.maximum),
                "cheapest_hour": {
                    "start": stats.cheapest_hour_start.isoformat(),
                    "average": _round(stats.cheapest_hour_average),
                },
                "negative_slots": stats.negative_slots,
            },
            "period_stats": {
                "month_average": _round(period.month_average),
                "month_days_covered": period.month_days_covered,
                "month_days_total": period.month_days_total,
                "year_average": _round(period.year_average),
                "year_days_covered": period.year_days_covered,
                "year_days_total": period.year_days_total,
                "workdays_average_year": _round(period.workdays_average_year),
                "workdays_slot_count": period.workdays_slot_count,
            },
        }
    )


def _slot_json(slot: SlotInfo) -> dict:
    return {
        "position": slot.position,
        "start": slot.start.isoformat(),
        "price": slot.price,
    }


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def _error(status: int, message: str) -> tuple[Response, int]:
    return jsonify({"error": message}), status