from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.config import get_settings
from app.tools import ChatContext, build_tools

TZ = ZoneInfo("Europe/Madrid")


class FakeCalendar:
    def __init__(self, busy=None, existing_emails=()):
        self.busy = busy or []
        self.existing_emails = set(existing_emails)
        self.created = []

    def busy_intervals(self, start, end):
        return [(s, e) for s, e in self.busy if s < end and e > start]

    def has_upcoming_booking_for(self, email, now, until):
        return email in self.existing_emails

    def create_meeting(self, name, email, start, end, reason):
        self.created.append((name, email, start, end, reason))
        return {"id": "evt1", "link": "https://calendar", "meet": "https://meet.example"}


class FakeGoogle:
    def __init__(self, calendar):
        self.calendar = calendar
        self.drive = None


class FakeTelegram:
    def __init__(self):
        self.documents = []

    def send_document(self, chat_id, content, filename, caption=None):
        self.documents.append((chat_id, content, filename))


def _tools(calendar=None, telegram=None, drive=None):
    settings = get_settings()
    google = FakeGoogle(calendar or FakeCalendar())
    google.drive = drive
    ctx = ChatContext(
        settings=settings,
        google=google,
        telegram=telegram or FakeTelegram(),
        chat_id=99,
    )
    return {t.name: t for t in build_tools(ctx)}


def _next_weekday_at(hour_minute_days_ahead: int, hour: int, minute: int = 0) -> datetime:
    """A weekday, at least 3 days out, at the given local time."""
    day = datetime.now(TZ) + timedelta(days=hour_minute_days_ahead)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def test_create_meeting_books_valid_slot():
    calendar = FakeCalendar()
    tools = _tools(calendar=calendar)
    start = _next_weekday_at(4, 10)
    result = tools["create_meeting"].run(
        name="Ana Pérez",
        email="ana@example.com",
        date_time=start.replace(tzinfo=None).isoformat(),
        reason="Intro call",
    )
    assert "booked" in result.lower()
    assert "https://meet.example" in result
    assert len(calendar.created) == 1
    assert calendar.created[0][1] == "ana@example.com"


def test_create_meeting_rejects_invalid_email():
    calendar = FakeCalendar()
    tools = _tools(calendar=calendar)
    start = _next_weekday_at(4, 10)
    result = tools["create_meeting"].run(
        name="Ana", email="not-an-email", date_time=start.isoformat(), reason="Call"
    )
    assert "email" in result.lower()
    assert calendar.created == []


def test_create_meeting_rejects_off_grid_time():
    calendar = FakeCalendar()
    tools = _tools(calendar=calendar)
    start = _next_weekday_at(4, 10, 15)
    result = tools["create_meeting"].run(
        name="Ana", email="ana@example.com", date_time=start.isoformat(), reason="Call"
    )
    assert "valid slot" in result
    assert calendar.created == []


def test_create_meeting_rejects_busy_slot():
    start = _next_weekday_at(4, 10)
    calendar = FakeCalendar(busy=[(start, start + timedelta(minutes=30))])
    tools = _tools(calendar=calendar)
    result = tools["create_meeting"].run(
        name="Ana", email="ana@example.com", date_time=start.isoformat(), reason="Call"
    )
    assert "no longer free" in result
    assert calendar.created == []


def test_create_meeting_one_active_booking_per_email():
    calendar = FakeCalendar(existing_emails=["ana@example.com"])
    tools = _tools(calendar=calendar)
    start = _next_weekday_at(4, 10)
    result = tools["create_meeting"].run(
        name="Ana", email="ana@example.com", date_time=start.isoformat(), reason="Call"
    )
    assert "already has" in result
    assert calendar.created == []


def test_create_meeting_enforces_notice_period():
    calendar = FakeCalendar()
    tools = _tools(calendar=calendar)
    soon = datetime.now(TZ) + timedelta(hours=2)
    soon = soon.replace(minute=0, second=0, microsecond=0)
    result = tools["create_meeting"].run(
        name="Ana", email="ana@example.com", date_time=soon.isoformat(), reason="Call"
    )
    assert "notice" in result
    assert calendar.created == []


def test_check_availability_rejects_bad_dates():
    tools = _tools()
    assert "YYYY-MM-DD" in tools["check_availability"].run(start_date="tomorrow", end_date="x")


def test_check_availability_does_not_leak_event_details():
    start = _next_weekday_at(4, 10)
    calendar = FakeCalendar(busy=[(start, start + timedelta(hours=1))])
    tools = _tools(calendar=calendar)
    day = start.date().isoformat()
    result = tools["check_availability"].run(start_date=day, end_date=day)
    assert "Free slots" in result
    assert f"{start:%H:%M} to" not in result  # the busy 10:00-11:00 block is not offered
    assert f"{start + timedelta(hours=1):%H:%M} to" in result


def test_send_cv_pdf_without_configuration():
    tools = _tools()
    assert "not configured" in tools["send_cv_pdf"].run()


def test_send_cv_pdf_sends_document():
    class FakeDrive:
        def download_file(self, file_id):
            assert file_id == "abc"
            return b"%PDF-1.4 fake"

    telegram = FakeTelegram()
    import os

    os.environ["CV_PDF_DRIVE_FILE_ID"] = "abc"
    try:
        get_settings.cache_clear()
        tools = _tools(telegram=telegram, drive=FakeDrive())
        result = tools["send_cv_pdf"].run()
    finally:
        del os.environ["CV_PDF_DRIVE_FILE_ID"]
        get_settings.cache_clear()
    assert "sent" in result
    assert telegram.documents == [(99, b"%PDF-1.4 fake", "CV.pdf")]
