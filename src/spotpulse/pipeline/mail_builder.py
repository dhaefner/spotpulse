from collections import Counter
from datetime import date, datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape

from src.spotpulse.pipeline.chart_renderer import ZONE_LABEL
from src.spotpulse.pipeline.enricher import (
    HIGH_PRICE_THRESHOLD,
    SLOTS_PER_HOUR,
    DayStats,
    SlotInfo,
)
from src.spotpulse.pipeline.period_stats import PeriodStats
from src.spotpulse.utils.time_utils import UTC

SLOT_COLUMNS = (":00", ":15", ":30", ":45")
SLOT_MINUTES = 15

HourRow = tuple[str, list[str]]  # (hour label, one cell per quarter-hour)


def build_message(
    *,
    sender: str,
    recipient_email: str,
    recipient_name: str | None,
    day: date,
    stats: DayStats,
    period: PeriodStats,
    high_slots: list[SlotInfo],
    chart_png: bytes,
) -> EmailMessage:
    """Build one mail: plain text fallback plus HTML with the chart embedded inline."""
    rows = _rows(stats, period)
    hour_rows = _hour_rows(high_slots)
    high_title = (
        f"Slots above {HIGH_PRICE_THRESHOLD:.2f} EUR/MWh: {len(high_slots)} of {stats.slot_count}"
    )
    greeting = f"Hello {recipient_name}," if recipient_name else "Hello,"

    message = EmailMessage()
    message["Subject"] = f"Day-ahead prices {ZONE_LABEL} for {day.isoformat()}"
    message["From"] = sender
    message["To"] = formataddr((recipient_name or "", recipient_email))
    message.set_content(_text_body(greeting, day, rows, high_title, hour_rows))

    chart_cid = make_msgid(domain="spotpulse.local")  # includes angle brackets
    message.add_alternative(
        _html_body(greeting, day, rows, high_title, hour_rows, chart_cid[1:-1]),
        subtype="html",
    )
    message.get_payload()[1].add_related(
        chart_png, maintype="image", subtype="png", cid=chart_cid
    )
    return message


def _rows(stats: DayStats, period: PeriodStats) -> list[tuple[str, str]]:
    rows = [
        ("Day average", _price(stats.average)),
        ("Minimum", f"{_price(stats.minimum.price)} at {stats.minimum.start:%H:%M}"),
        ("Maximum", f"{_price(stats.maximum.price)} at {stats.maximum.start:%H:%M}"),
        ("Cheapest hour",
         f"{_price(stats.cheapest_hour_average)} from {stats.cheapest_hour_start:%H:%M}"),
    ]
    if stats.negative_slots:
        rows.append(("Negative-price slots", str(stats.negative_slots)))
    rows += [
        ("Month average", _period_value(
            period.month_average, period.month_days_covered, period.month_days_total)),
        ("Year average", _period_value(
            period.year_average, period.year_days_covered, period.year_days_total)),
        # The workdays average is computed from the year's data, so it shares its coverage
        ("Workdays average (Mon 06:00 - Sat 06:00)", _period_value(
            period.workdays_average_year, period.year_days_covered, period.year_days_total)),
    ]
    return rows


def _hour_rows(slots: list[SlotInfo]) -> list[HourRow]:
    """Group slots into one row per clock hour, with one cell per quarter-hour.

    Hours are keyed by their UTC start so the repeated hour on the day the
    clocks go back stays two separate rows; its label then gets the UTC offset.
    """
    cells_by_hour: dict[datetime, list[str]] = {}
    local_hour: dict[datetime, datetime] = {}
    for slot in slots:
        key = slot.start.astimezone(UTC).replace(minute=0)
        cells = cells_by_hour.setdefault(key, [""] * SLOTS_PER_HOUR)
        cells[slot.start.minute // SLOT_MINUTES] = _price(slot.price)
        local_hour.setdefault(key, slot.start.replace(minute=0))

    texts = {key: value.strftime("%H:%M") for key, value in local_hour.items()}
    counts = Counter(texts.values())
    result: list[HourRow] = []
    for key in sorted(cells_by_hour):
        label = texts[key]
        if counts[label] > 1:
            label += f" (UTC{local_hour[key]:%z})"
        result.append((label, cells_by_hour[key]))
    return result


def _price(value: float) -> str:
    return f"{value:.2f}"


def _period_value(value: float | None, covered: int, total: int) -> str:
    if value is None:
        return "n/a"
    note = "" if covered == total else f" (based on {covered} of {total} days)"
    return f"{_price(value)}{note}"


def _text_body(
    greeting: str,
    day: date,
    rows: list[tuple[str, str]],
    high_title: str,
    hour_rows: list[HourRow],
) -> str:
    lines = [
        greeting,
        "",
        f"Day-ahead prices {ZONE_LABEL} for {day.isoformat()} (EUR/MWh, times in Europe/Berlin):",
        "",
        *(f"{label}: {value}" for label, value in rows),
        "",
        high_title,
    ]
    if hour_rows:
        lines.append(f"{'Hour':<17}" + "".join(f"{column:>9}" for column in SLOT_COLUMNS))
        for label, cells in hour_rows:
            lines.append(f"{label:<17}" + "".join(f"{cell or '-':>9}" for cell in cells))
    else:
        lines.append("No slot exceeds this price.")
    lines += ["", "The price chart is included in the HTML version of this mail."]
    return "\n".join(lines)


def _html_body(
    greeting: str,
    day: date,
    rows: list[tuple[str, str]],
    high_title: str,
    hour_rows: list[HourRow],
    chart_cid: str,
) -> str:
    table_rows = "".join(
        f'<tr><td style="padding:4px 16px 4px 0;color:#57606a;">{escape(label)}</td>'
        f'<td style="padding:4px 0;font-weight:600;">{escape(value)}</td></tr>'
        for label, value in rows
    )
    return f"""<html>
<body style="font-family:Arial,Helvetica,sans-serif;color:#1f2328;">
<p>{escape(greeting)}</p>
<p>Day-ahead prices {ZONE_LABEL} for <strong>{day.isoformat()}</strong>
(EUR/MWh, times in Europe/Berlin):</p>
<table style="border-collapse:collapse;margin-bottom:16px;">{table_rows}</table>
<img src="cid:{chart_cid}" alt="Price chart for {day.isoformat()}"
     style="max-width:100%;height:auto;">
{_high_html(high_title, hour_rows)}
</body>
</html>"""


def _high_html(title: str, hour_rows: list[HourRow]) -> str:
    heading = f'<p style="margin:16px 0 4px;"><strong>{escape(title)}</strong></p>'
    if not hour_rows:
        return f"{heading}<p>No slot exceeds this price.</p>"

    header = "".join(
        f'<th style="padding:2px 0 2px 14px;text-align:right;color:#57606a;">{column}</th>'
        for column in SLOT_COLUMNS
    )
    body = "".join(
        f'<tr><td style="padding:2px 12px 2px 0;color:#57606a;">{escape(label)}</td>'
        + "".join(
            f'<td style="padding:2px 0 2px 14px;text-align:right;">{cell or "&ndash;"}</td>'
            for cell in cells
        )
        + "</tr>"
        for label, cells in hour_rows
    )
    return (
        f"{heading}"
        f'<table style="border-collapse:collapse;font-size:13px;">'
        f"<tr><th></th>{header}</tr>{body}</table>"
    )