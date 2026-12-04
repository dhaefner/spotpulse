import logging
from dataclasses import dataclass
from datetime import date
from enum import Enum

from sqlalchemy.orm import Session

from src.spotpulse.pipeline.entsoe_client import fetch_day_ahead_xml
from src.spotpulse.pipeline.parser import parse_day_ahead
from src.spotpulse.pipeline.validator import validate_prices
from src.spotpulse.repositories.price_repository import PriceRepository
from src.spotpulse.utils.time_utils import expected_positions

logger = logging.getLogger(__name__)


class PipelineStatus(Enum):
    SKIPPED = "skipped"  # complete data already in the database
    STORED = "stored"  # fetched, validated and saved


@dataclass(frozen=True)
class PipelineResult:
    delivery_date: date
    status: PipelineStatus
    price_count: int


def run_pipeline(db: Session, day: date) -> PipelineResult:
    """Fetch, parse, validate and store the day-ahead prices for one delivery day.

    Does nothing if the database already holds all prices for the day.
    Storing is atomic: either all prices are saved or none.

    Raises EntsoeNoDataError if the prices are not published yet, so callers
    (e.g. the scheduler) can retry later.
    """
    repo = PriceRepository(db)
    expected = expected_positions(day)
    existing = repo.count_by_date(day)

    if existing == expected:
        logger.info("Prices for %s already stored (%d slots), skipping", day, existing)
        return PipelineResult(day, PipelineStatus.SKIPPED, existing)

    if existing:
        logger.warning(
            "Found incomplete data for %s (%d of %d slots), reloading", day, existing, expected
        )

    xml = fetch_day_ahead_xml(day)
    prices = parse_day_ahead(xml, day)
    validate_prices(day, prices)

    try:
        repo.upsert_many(day, prices)
        db.commit()
    except Exception:
        db.rollback()
        raise

    logger.info("Stored %d prices for %s", len(prices), day)
    return PipelineResult(day, PipelineStatus.STORED, len(prices))