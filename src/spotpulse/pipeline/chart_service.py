import logging
from datetime import date

from sqlalchemy.orm import Session

from src.spotpulse.pipeline.chart_renderer import render_day_chart
from src.spotpulse.pipeline.enricher import enrich
from src.spotpulse.pipeline.runner import PipelineStatus
from src.spotpulse.pipeline.validator import validate_prices
from src.spotpulse.pipeline.period_stats import compute_period_stats
from src.spotpulse.repositories.chart_repository import ChartRepository
from src.spotpulse.repositories.price_repository import PriceRepository


logger = logging.getLogger(__name__)


class ChartError(Exception):
    """The chart cannot be created, e.g. because prices are missing."""


def generate_chart(db: Session, day: date) -> PipelineStatus:
    """Render and store the chart for a delivery day.

    Does nothing if a chart for the day already exists. Requires the prices of
    the day to be stored (run the pipeline first).
    """
    charts = ChartRepository(db)
    if charts.exists(day):
        logger.info("Chart for %s already stored, skipping", day)
        return PipelineStatus.SKIPPED

    rows = PriceRepository(db).get_by_date(day)
    if not rows:
        raise ChartError(f"No prices stored for {day}, run the pipeline first")

    prices = {row.position: row.price for row in rows}
    validate_prices(day, prices)  # guarantees a complete day before rendering

    image = render_day_chart(
        day,
        prices,
        enrich(day, prices),
        compute_period_stats(PriceRepository(db), day),
    )

    try:
        charts.save(day, image)
        db.commit()
    except Exception:
        db.rollback()
        raise

    logger.info("Stored chart for %s (%d bytes)", day, len(image))
    return PipelineStatus.STORED