from datetime import date, datetime, timezone

import pytest

from src.spotpulse.utils.time_utils import (
    day_bounds_utc, entsoe_period, expected_positions,
    next_delivery_date, position_to_local, position_to_utc,
)


def test_normal_day_has_96_positions():
    assert expected_positions(date(2026, 12, 3)) == 96


def test_spring_forward_has_92_positions():
    assert expected_positions(date(2026, 3, 29)) == 92


def test_fall_back_has_100_positions():
    assert expected_positions(date(2026, 10, 25)) == 100


def test_bounds_winter_and_summer():
    s, e = day_bounds_utc(date(2026, 12, 3))
    assert (s.hour, e.hour) == (23, 23) and s.day == 2
    s, _ = day_bounds_utc(date(2026, 7, 1))
    assert s.hour == 22 and s.day == 30


def test_entsoe_period_format():
    assert entsoe_period(date(2026, 12, 3)) == ("202612022300", "202612032300")


def test_position_mapping():
    first = position_to_local(date(2026, 12, 3), 1)
    assert (first.hour, first.minute) == (0, 0)
    last = position_to_local(date(2026, 12, 3), 96)
    assert (last.hour, last.minute) == (23, 45)
    assert position_to_utc(date(2026, 12, 3), 2).minute == 15


def test_position_out_of_range():
    with pytest.raises(ValueError):
        position_to_utc(date(2026, 3, 29), 93)
    with pytest.raises(ValueError):
        position_to_utc(date(2026, 12, 3), 0)


def test_next_delivery_date_uses_market_time():
    # 23:30 UTC am 3.12. ist bereits 00:30 am 4.12. in Berlin
    now = datetime(2026, 12, 3, 23, 30, tzinfo=timezone.utc)
    assert next_delivery_date(now) == date(2026, 12, 5)