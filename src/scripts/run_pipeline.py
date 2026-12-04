import logging
import sys
from datetime import date

from src.spotpulse.core.database import Base, SessionLocal, engine
from src.spotpulse.models import *
from src.spotpulse.pipeline.enricher import enrich
from src.spotpulse.pipeline.runner import run_pipeline
from src.spotpulse.repositories.price_repository import PriceRepository
from src.spotpulse.utils.time_utils import next_delivery_date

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

if __name__ == "__main__":
    main()