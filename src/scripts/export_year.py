"""
Export all day-ahead prices of a delivery year to an Excel file.

Usage:
    ```pyhton -m src.scripts.export_year 2025```
    ```python -m src.scripts.export_year -o exports/prices.xlsx```
"""

import argparse
import sys
from datetime import date, datetime, time, timedelta, timezone
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from sqlalchemy import select

from src.spotpulse.core.database import SessionLocal
from src.spotpulse.models.price import Price
LOCAL_TZ = ZoneInfo("Europe/Berlin")
HEADERS = ["Delivery date", "Position", "Start", "End", "Price (EUR/MWh)"]

def load_prices(year: int) -> list[Price]:
    """Return all prices of the given year, 
    ordered by date and position."""

    stmt = (
        select(Price)
        .where(Price.delivery_date.between(date(year, 1, 1), date(year, 12, 31)))
        .order_by(Price.delivery_date, Price.position)
    )

    with SessionLocal() as session:
        return list(session.scalars(stmt))

def slot_times(day: date, position: int, length: timedelta) -> tuple[datetime, datetime]:
    """Return local start and end of a slot,
    respecting DST changes."""
    # Calculate in UTS, otherwise days with a clock change would be wrong
    midnight = datetime.combine(day, time.min, LOCAL_TZ).astimezone(timezone.utc)
    start = midnight + (position -1) * length
    end = start + length
    # Exel does not support timezone-aware datetime
    return (
        start.astimezone(LOCAL_TZ).replace(tzinfo=None),
        end.astimezone(LOCAL_TZ).replace(tzinfo=None),
    )

def write_excel(prices: list[Price], year: int, path: Path) -> None:
    """Write the prices to an Excel file."""
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(f"Prices {year}")

    # Layout settings must be set before the first row in write-only mode
    sheet.freeze_panes = "A2"
    for column, width in zip("ABCDE", (15, 10, 18, 18, 18)):
        sheet.column_dimensions[column].width = width
    sheet.auto_filter.ref = f"A1:E{len(prices) +1}"

    def cell(value, number_format: str | None = None, bold: bool = False):
        result = WriteOnlyCell(sheet, value=value)
        if number_format:
            result.number_format = number_format
        if bold:
            result.font = Font(bold=True)
        return result

    sheet.append([cell(header, bold=True) for header in HEADERS])

    for day, group in groupby(prices, key=lambda p: p.delivery_date):
        day_prices = list(group)
        # A day with at most 25 positions is hourly data (25 = end of DST)
        hourly = day_prices[-1].position <= 25
        length = timedelta(minutes=60 if hourly else 15)

        for price in day_prices:
            start, end = slot_times(day, price.position, length)
            sheet.append(
                [
                    cell(day, "DD.MM.YYYY"),
                    cell(price.position),
                    cell(start, "DD.MM.YYYY HH:MM"),
                    cell(end, "DD.MM.YYYY HH:MM"),
                    cell(price.price, "#,##00"),
                ]
            )

    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export a year of prices to Excel.")
    parser.add_argument("year", type=int, help="delivery year, e.g. 2025")
    parser.add_argument("-o", "--output", type=Path, help="target .xlsx file")
    args = parser.parse_args(argv)

    if not 1 <= args.year <= 9999:
        parser.error("year must be between 1 and 9999")

    output = args.output or Path("exports") / f"spotpulse_prices_{args.year}.xlsx"

    prices = load_prices(args.year)
    if not prices:
        print(f"No prices found for {args.year}.", file=sys.stderr)
        return 1


    write_excel(prices, args.year, output)
    print(f"Exported {len(prices)} row to {output}")
    return 0

if __name__ == "__main__":
    sys.exit(main())