import logging
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import insert, select

from src.spotpulse.core.database import SessionLocal
from src.spotpulse.models.price import Price
from src.spotpulse.pipeline.validator import ValidationError, validate_prices
from src.spotpulse.utils.time_utils import expected_positions

logger = logging.getLogger(__name__)

SOURCE_QUERY = 'SELECT "date", "position", "value" FROM energy_price'

VALUE_DIVISOR = 1

DAYS_PER_COMMIT = 100
SLOTS_PER_SOURCE_HOUR = 4


def _parse_date(value: int) -> date:
    """The source stores dates as yyyymmdd integers, e.g. 20241203."""
    try:
        return datetime.strptime(str(value), "%Y%m%d").date()
    except ValueError as exc:
        raise ValueError(f"Unsupported date value in source: {value!r} (expected yyyymmdd)") from exc


def read_source(path: Path) -> dict[date, dict[int, int]]:
    """Read the source file (read-only) and group it as {day: {position: raw value}}."""
    uri = f"{path.resolve().as_uri()}?mode=ro"
    days: dict[date, dict[int, int]] = defaultdict(dict)
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        for raw_date, position, value in conn.execute(SOURCE_QUERY):
            days[_parse_date(raw_date)][position] = value
    return days


def to_slots(day: date, raw: dict[int, int]) -> dict[int, float]:
    """Convert one source day to 15-minute slots {position: EUR/MWh}.

    Hourly days (e.g. 24 positions) are expanded: the price of an hour applies
    to each of its four quarter-hours.
    """
    expected = expected_positions(day)
    if len(raw) == expected:
        factor = 1
    elif len(raw) * SLOTS_PER_SOURCE_HOUR == expected:
        factor = SLOTS_PER_SOURCE_HOUR
    else:
        raise ValidationError(
            f"{len(raw)} source positions, expected {expected} (15 min) "
            f"or {expected // SLOTS_PER_SOURCE_HOUR} (hourly)"
        )

    slots: dict[int, float] = {}
    for position, value in raw.items():
        price = value / VALUE_DIVISOR
        for k in range(factor):
            slots[factor * (position - 1) + 1 + k] = price
    return slots


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit("Usage: python -m src.scripts.import_legacy_prices <path-to-sqlite-file> [--dry-run]")
    dry_run = "--dry-run" in sys.argv

    source = read_source(Path(args[0]))
    logger.info("Read %d delivery days from the source", len(source))

    valid: dict[date, dict[int, float]] = {}
    rejected: dict[date, str] = {}
    hourly_days = 0
    for day, raw in sorted(source.items()):
        try:
            prices = to_slots(day, raw)
            validate_prices(day, prices)
        except ValidationError as exc:
            rejected[day] = str(exc)
            continue
        valid[day] = prices
        if len(prices) != len(raw):
            hourly_days += 1

    with SessionLocal() as db:
        existing = set(db.scalars(select(Price.delivery_date).distinct()))
        todo = [d for d in sorted(valid) if d not in existing]

        print(f"valid days:            {len(valid)} ({hourly_days} hourly, expanded to 15 min)")
        print(f"already in database:   {len(valid) - len(todo)} (skipped)")
        print(f"to import:             {len(todo)}")
        print(f"rejected:              {len(rejected)}")
        for day, reason in list(rejected.items())[:20]:
            print(f"  {day}: {reason}")
        if len(rejected) > 20:
            print(f"  ... and {len(rejected) - 20} more")
        if valid:
            all_prices = [v for prices in valid.values() for v in prices.values()]
            print(f"first / last day:      {min(valid)} / {max(valid)}")
            print(f"price range:           {min(all_prices):.2f} to {max(all_prices):.2f} EUR/MWh")

        if dry_run:
            print("Dry run, nothing written.")
            return

        for i in range(0, len(todo), DAYS_PER_COMMIT):
            chunk = todo[i : i + DAYS_PER_COMMIT]
            rows = [
                {"delivery_date": d, "position": p, "price": v}
                for d in chunk
                for p, v in valid[d].items()
            ]
            try:
                db.execute(insert(Price), rows)
                db.commit()
            except Exception:
                db.rollback()
                raise
            logger.info("Imported days %s to %s (%d rows)", chunk[0], chunk[-1], len(rows))

    print("Done.")


if __name__ == "__main__":
    main()