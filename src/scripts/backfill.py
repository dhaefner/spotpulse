import argparse
import logging
import sys
import time
from datetime import date, timedelta

from src.spotpulse.core.database import SessionLocal
from src.spotpulse.pipeline.entsoe_client import EntsoeAuthError, EntsoeError
from src.spotpulse.pipeline.parser import ParseError
from src.spotpulse.pipeline.runner import PipelineStatus, run_pipeline
from src.spotpulse.pipeline.validator import ValidationError
from src.spotpulse.utils.time_utils import next_delivery_date

logger = logging.getLogger(__name__)

PAUSE_SECONDS = 1.0  # pause between ENTSO-E requests


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load day-ahead prices for given delivery days.")
    parser.add_argument("days", nargs="*", type=date.fromisoformat,
                        help="delivery days as YYYY-MM-DD")
    parser.add_argument("--from", dest="start", type=date.fromisoformat,
                        help="first day of a range")
    parser.add_argument("--to", dest="end", type=date.fromisoformat,
                        help="last day of the range (default: next delivery day)")
    return parser.parse_args()


def collect_days(args: argparse.Namespace) -> list[date]:
    days = set(args.days)
    if args.start:
        end = args.end or next_delivery_date()
        days.update(args.start + timedelta(n) for n in range((end - args.start).days + 1))
    return sorted(days)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    days = collect_days(parse_args())
    if not days:
        sys.exit("Give delivery days or a range with --from")

    counts = {status: 0 for status in PipelineStatus}
    failed: dict[date, str] = {}

    for day in days:
        made_request = True
        with SessionLocal() as db:  # one session per day, a failure cannot affect later days
            try:
                result = run_pipeline(db, day)
                counts[result.status] += 1
                made_request = result.status is not PipelineStatus.SKIPPED
            except EntsoeAuthError:
                raise  # invalid key: continuing with other days is pointless
            except (EntsoeError, ParseError, ValidationError) as exc:
                failed[day] = f"{type(exc).__name__}: {exc}"
                logger.warning("%s failed: %s", day, failed[day])
        if made_request:
            time.sleep(PAUSE_SECONDS)

    print(f"stored:  {counts[PipelineStatus.STORED]}")
    print(f"skipped: {counts[PipelineStatus.SKIPPED]} (already complete in the database)")
    print(f"failed:  {len(failed)}")
    for day, reason in failed.items():
        print(f"  {day}: {reason}")


if __name__ == "__main__":
    main()