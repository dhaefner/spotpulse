import argparse
import logging
import sys
import time
from datetime import date

from src.spotpulse.core.config import settings
from src.spotpulse.core.database import SessionLocal
from src.spotpulse.pipeline.chart_service import generate_chart
from src.spotpulse.pipeline.entsoe_client import EntsoeAuthError, EntsoeError
from src.spotpulse.pipeline.mail_service import send_daily_mail
from src.spotpulse.pipeline.runner import run_pipeline
from src.spotpulse.utils.time_utils import next_delivery_date

logger = logging.getLogger(__name__)

# ENTSO-E publishes the next day's prices around 13:00 Berlin time, so the job
# may start earlier and waits for them.
RETRY_INTERVAL_SECONDS = 10 * 60
MAX_WAIT_SECONDS = 4 * 60 * 60


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Daily job: prices, chart and mail.")
    parser.add_argument("day", nargs="?", type=date.fromisoformat,
                        help="delivery day as YYYY-MM-DD (default: next delivery day)")
    parser.add_argument("--no-wait", action="store_true",
                        help="fail immediately if the prices are not published yet")
    return parser.parse_args()


def fetch_prices(day: date, wait: bool) -> None:
    """Run the price pipeline, retrying while the prices are not available yet."""
    deadline = time.monotonic() + MAX_WAIT_SECONDS
    while True:
        try:
            with SessionLocal() as db:
                run_pipeline(db, day)
            return
        except EntsoeAuthError:
            raise  # an invalid key will not fix itself
        except EntsoeError as exc:  # includes EntsoeNoDataError
            if not wait or time.monotonic() + RETRY_INTERVAL_SECONDS > deadline:
                raise
            logger.info(
                "Prices for %s not available yet (%s), retrying in %d minutes",
                day, type(exc).__name__, RETRY_INTERVAL_SECONDS // 60,
            )
        time.sleep(RETRY_INTERVAL_SECONDS)


def main() -> int:
    """Fetch prices, create the chart and send the mail. Returns the process exit code."""
    args = parse_args()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    day = args.day or next_delivery_date()
    logger.info("Starting daily job for %s", day)

    try:
        fetch_prices(day, wait=not args.no_wait)

        with SessionLocal() as db:
            generate_chart(db, day)

        with SessionLocal() as db:
            result = send_daily_mail(db, day)
    except Exception:
        logger.exception("Daily job for %s failed", day)
        return 1

    if result.failed_recipients:
        logger.error("Mail for %s was not delivered to: %s",
                     day, ", ".join(result.failed_recipients))
        return 1

    logger.info("Daily job for %s finished (mail: %s)", day, result.status.value)
    return 0


if __name__ == "__main__":
    sys.exit(main())