from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.scheduling import (
    booking_window_error,
    free_slots,
    is_on_grid,
    is_valid_email,
    parse_local_datetime,
)

TZ = ZoneInfo("Europe/Madrid")


def dt(*args) -> datetime:
    return datetime(*args, tzinfo=TZ)


def test_free_slots_skips_weekends_and_respects_working_hours():
    # Mon 2026-12-14 to Sun 2026-12-20
    start, end = dt(2026, 12, 14), dt(2026, 12, 21)
    slots = free_slots([], start, end, TZ, 9, 18, 30)
    days = {s.date() for s in slots}
    assert all(s.weekday() < 5 for s in slots)
    assert len(days) == 5
    # 9 hours = 18 half-hour slots per day
    assert len(slots) == 5 * 18
    assert slots[0] == dt(2026, 12, 14, 9, 0)
    assert slots[-1] == dt(2026, 12, 18, 17, 30)


def test_busy_block_removes_overlapping_slots():
    busy = [(dt(2026, 12, 14, 10, 0), dt(2026, 12, 14, 11, 0))]
    slots = free_slots(busy, dt(2026, 12, 14), dt(2026, 12, 15), TZ, 9, 18, 30)
    starts = {s.time() for s in slots}
    assert dt(2026, 12, 14, 9, 30).time() in starts
    assert dt(2026, 12, 14, 11, 0).time() in starts
    assert dt(2026, 12, 14, 10, 0).time() not in starts
    assert dt(2026, 12, 14, 10, 30).time() not in starts


def test_partial_overlap_blocks_slot():
    busy = [(dt(2026, 12, 14, 10, 15), dt(2026, 12, 14, 10, 45))]
    slots = free_slots(busy, dt(2026, 12, 14), dt(2026, 12, 15), TZ, 9, 18, 30)
    times = [s.time() for s in slots]
    assert dt(2026, 12, 14, 10, 0).time() not in times  # overlaps 10:15
    assert dt(2026, 12, 14, 10, 30).time() not in times  # overlaps 10:45
    assert dt(2026, 12, 14, 11, 0).time() in times


def test_window_start_excludes_earlier_slots():
    window_start = dt(2026, 12, 14, 12, 0)
    slots = free_slots([], window_start, dt(2026, 12, 15), TZ, 9, 18, 30)
    assert min(slots) == dt(2026, 12, 14, 12, 0)


def test_is_on_grid():
    assert is_on_grid(dt(2026, 12, 14, 9, 0), 9, 18, 30)
    assert is_on_grid(dt(2026, 12, 14, 17, 30), 9, 18, 30)
    assert not is_on_grid(dt(2026, 12, 14, 17, 45), 9, 18, 30)  # off grid
    assert not is_on_grid(dt(2026, 12, 14, 18, 0), 9, 18, 30)  # after hours
    assert not is_on_grid(dt(2026, 12, 14, 8, 30), 9, 18, 30)  # before hours
    assert not is_on_grid(dt(2026, 12, 19, 10, 0), 9, 18, 30)  # Saturday


def test_booking_window_enforces_notice_and_horizon():
    now = dt(2026, 12, 10, 12, 0)
    too_soon = now + timedelta(hours=10)
    too_far = now + timedelta(days=16)
    ok = now + timedelta(days=3)
    assert booking_window_error(too_soon, now, 24, 15) is not None
    assert booking_window_error(too_far, now, 24, 15) is not None
    assert booking_window_error(ok, now, 24, 15) is None


def test_parse_local_datetime_defaults_to_timezone():
    parsed = parse_local_datetime("2026-12-14T10:00", TZ)
    assert parsed == dt(2026, 12, 14, 10, 0)
    assert parsed.tzinfo is not None


def test_email_validation():
    assert is_valid_email("ana@example.com")
    assert not is_valid_email("ana@")
    assert not is_valid_email("ana example@x.com")
    assert not is_valid_email("")
