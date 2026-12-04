import logging
import sys
from datetime import date
from pathlib import Path

from src.spotpulse.core.database import Base, SessionLocal, engine
from src.spotpulse.models import *
from src.spotpulse.pipeline.enricher import enrich
from src.spotpulse.pipeline.period_stats import compute_period_stats
from src.spotpulse.pipeline.runner import run_pipeline
from src.spotpulse.repositories.price_repository import PriceRepository
from src.spotpulse.utils.time_utils import next_delivery_date
from src.spotpulse.pipeline.chart_service import generate_chart
from src.spotpulse.repositories.chart_repository import ChartRepository

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: $(message)s")

    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else next_delivery_date()

    with SessionLocal() as db:
        result = run_pipeline(db, day)
        print(f"{result.delivery_date}: {result.status.value}, {result.price_count} prices")

        prices = {p.position: p.price for p in PriceRepository(db).get_by_date(day)}
        stats = enrich(day, prices)
        print(f"average: {stats.average} EUR/MWh")
        print(f"min:     {stats.minimum.price:.2f} at {stats.minimum.start:%H:%M}")
        print(f"max:     {stats.maximum.price:.2f} at {stats.maximum.start:%H:%M}")
        print(f"cheapest hour: {stats.cheapest_hour_start:%H:%M}"
              f"({stats.cheapest_hour_average:.2f} EUR/MWh")

        period = compute_period_stats(PriceRepository(db), day)
        print(f"month avg:      {period.month_average:.2f} "
              f"({period.month_days_covered}/{period.month_days_total} days)")
        print(f"year avg:       {period.year_average:.2f} "
              f"({period.year_days_covered}/{period.year_days_total} days)")
        print(f"workingdays avg: {period.workdays_average_year:.2f} "
              f"({period.workdays_slot_count} slots)")

        status = generate_chart(db, day)
        print(f"chart: {status.value}")
        Path(f"chart_{day}.png").write_bytes(ChartRepository(db).get_image(day))

if __name__ == "__main__":
    main()