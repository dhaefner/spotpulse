import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from xml.etree.ElementTree import Element

from src.spotpulse.utils.time_utils import day_bounds_utc, expected_positions

DEFAULT_CLASSIFICATION_SEQUENCE = 2

EXPECTED_RESOLUTION = "PT15M"
CURVE_TYPE_VARIABLE_BLOCK = "A03"  # omitted points repeat the previous value
TIME_FORMAT = "%Y-%m-%dT%H:%MZ"
SEQUENCE_TAG = "classificationSequence_AttributeInstanceComponent.position"


class ParseError(Exception):
    """The ENTSO-E document is invalid or does not match the requested day."""


def parse_day_ahead(
    xml: str,
    day: date,
    sequence: int = DEFAULT_CLASSIFICATION_SEQUENCE,
) -> dict[int, float]:
    """Parse a day-ahead price document into {position: price} for one delivery day.

    Positions are 1-based. The result is complete (one entry per 15-minute
    slot of the day) or a ParseError is raised.
    """
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ParseError("Response is not valid XML") from exc

    if _local(root.tag) != "Publication_MarketDocument":
        raise ParseError(f"Unexpected root element: {_local(root.tag)}")

    series = _select_series(root, sequence)
    period = _single_period(series)

    resolution = _text(period, "resolution")
    if resolution != EXPECTED_RESOLUTION:
        raise ParseError(f"Unsupported resolution {resolution}, expected {EXPECTED_RESOLUTION}")

    interval = _required_child(period, "timeInterval")
    start = _parse_time(_text(interval, "start"))
    end = _parse_time(_text(interval, "end"))
    expected_start, expected_end = day_bounds_utc(day)
    if (start, end) != (expected_start, expected_end):
        raise ParseError(
            f"Document covers {start:%Y-%m-%d %H:%M}Z to {end:%Y-%m-%d %H:%M}Z, "
            f"but delivery day {day} spans {expected_start:%Y-%m-%d %H:%M}Z "
            f"to {expected_end:%Y-%m-%d %H:%M}Z"
        )

    total = expected_positions(day)
    points = _read_points(period, total)

    if _text(series, "curveType") == CURVE_TYPE_VARIABLE_BLOCK:
        return _fill_gaps(points, total)

    if len(points) != total:
        raise ParseError(f"Expected {total} points, got {len(points)}")
    return dict(sorted(points.items()))


def _read_points(period: Element, total: int) -> dict[int, float]:
    points: dict[int, float] = {}
    for point in _children(period, "Point"):
        try:
            position = int(_text(point, "position"))
            price = float(_text(point, "price.amount"))
        except ValueError as exc:
            raise ParseError("Point with non-numeric position or price") from exc
        if not 1 <= position <= total:
            raise ParseError(f"Position {position} out of range (1..{total})")
        if position in points:
            raise ParseError(f"Duplicate position {position}")
        points[position] = price
    return points


def _fill_gaps(points: dict[int, float], total: int) -> dict[int, float]:
    """Expand a compressed (A03) series: a missing position repeats the previous price."""
    if 1 not in points:
        raise ParseError("Compressed series has no point at position 1")
    result: dict[int, float] = {}
    last = points[1]
    for position in range(1, total + 1):
        last = points.get(position, last)
        result[position] = last
    return result


def _select_series(root: Element, sequence: int) -> Element:
    all_series = _children(root, "TimeSeries")
    if not all_series:
        raise ParseError("Document contains no TimeSeries")
    if len(all_series) == 1:
        return all_series[0]

    matching = [s for s in all_series if _sequence_of(s) == sequence]
    if len(matching) != 1:
        available = sorted(str(_sequence_of(s)) for s in all_series)
        raise ParseError(
            f"Expected exactly one TimeSeries with sequence {sequence}, "
            f"found {len(matching)} (available sequences: {', '.join(available)})"
        )
    return matching[0]


def _sequence_of(series: Element) -> int | None:
    element = _child(series, SEQUENCE_TAG)
    if element is None or element.text is None:
        return None
    try:
        return int(element.text.strip())
    except ValueError:
        return None


def _single_period(series: Element) -> Element:
    periods = _children(series, "Period")
    if len(periods) != 1:
        raise ParseError(f"Expected exactly one Period, found {len(periods)}")
    return periods[0]


def _parse_time(value: str) -> datetime:
    try:
        return datetime.strptime(value, TIME_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ParseError(f"Invalid timestamp: {value}") from exc


def _local(tag: str) -> str:
    """Tag name without XML namespace."""
    return tag.rsplit("}", 1)[-1]


def _children(element: Element, name: str) -> list[Element]:
    return [child for child in element if _local(child.tag) == name]


def _child(element: Element, name: str) -> Element | None:
    found = _children(element, name)
    return found[0] if found else None


def _required_child(element: Element, name: str) -> Element:
    child = _child(element, name)
    if child is None:
        raise ParseError(f"Missing element <{name}>")
    return child


def _text(element: Element, name: str) -> str:
    child = _required_child(element, name)
    if child.text is None or not child.text.strip():
        raise ParseError(f"Element <{name}> is empty")
    return child.text.strip()