"""Tools the CrewAI agent can call. Built per chat so they know who they serve."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from crewai.tools import tool

from app.config import Settings
from app.google_services import GoogleServices
from app.scheduling import (
    booking_window_error,
    free_slots,
    is_on_grid,
    is_valid_email,
    overlaps,
    parse_local_datetime,
)
from app.telegram import TelegramClient

logger = logging.getLogger(__name__)

# Serialises bookings so two chats cannot grab the same slot at once.
_BOOKING_LOCK = threading.Lock()
MAX_SLOTS_RETURNED = 60


@dataclass
class ChatContext:
    settings: Settings
    google: GoogleServices
    telegram: TelegramClient
    chat_id: int


def build_tools(ctx: ChatContext) -> list:
    s = ctx.settings
    tz = ZoneInfo(s.timezone)
    slot = timedelta(minutes=s.slot_minutes)

    @tool("check_availability")
    def check_availability(start_date: str, end_date: str) -> str:
        """Return free meeting slots between start_date and end_date (inclusive).
        Dates use YYYY-MM-DD. Only free times are returned, never event details.
        Use this before proposing times or booking."""
        try:
            first = date.fromisoformat(start_date.strip())
            last = date.fromisoformat(end_date.strip())
        except ValueError:
            return "Dates must use the YYYY-MM-DD format."
        if last < first:
            return "end_date must be on or after start_date."
        if (last - first).days > s.max_days_ahead:
            return f"Please ask for a range of at most {s.max_days_ahead} days."

        now = datetime.now(tz)
        window_start = max(
            datetime.combine(first, time(0), tzinfo=tz),
            now + timedelta(hours=s.min_notice_hours),
        )
        window_end = min(
            datetime.combine(last + timedelta(days=1), time(0), tzinfo=tz),
            now + timedelta(days=s.max_days_ahead),
        )
        if window_end <= window_start:
            return (
                f"No bookable slots in that range. Meetings need {s.min_notice_hours} "
                f"hours of notice and can be at most {s.max_days_ahead} days ahead."
            )

        try:
            busy = ctx.google.calendar.busy_intervals(window_start, window_end)
        except Exception:
            logger.exception("freebusy query failed")
            return "The calendar is unavailable right now. Please try again later."

        slots = free_slots(
            busy, window_start, window_end, tz,
            s.work_start_hour, s.work_end_hour, s.slot_minutes,
        )
        if not slots:
            return "No free slots in that range."

        lines = [
            f"- {start:%A %Y-%m-%d %H:%M} to {(start + slot):%H:%M}"
            for start in slots[:MAX_SLOTS_RETURNED]
        ]
        return f"Free slots (time zone {s.timezone}):\n" + "\n".join(lines)

    @tool("create_meeting")
    def create_meeting(name: str, email: str, date_time: str, reason: str) -> str:
        """Book a meeting. Requires the person's name, email, a brief reason, and a
        start time in ISO format (e.g. 2026-12-15T10:00) taken from check_availability.
        Only call this after all four values are known."""
        name = (name or "").strip()
        reason = (reason or "").strip()
        email = (email or "").strip()
        if not (2 <= len(name) <= 100):
            return "Please provide the person's name (2-100 characters)."
        if not (3 <= len(reason) <= 200):
            return "Please provide a brief reason for the meeting (3-200 characters)."
        if not is_valid_email(email):
            return "The email address is not valid. Please ask for it again."
        try:
            start = parse_local_datetime(date_time, tz)
        except ValueError:
            return "The date_time must be ISO format, e.g. 2026-12-15T10:00."

        now = datetime.now(tz)
        window_error = booking_window_error(
            start, now, s.min_notice_hours, s.max_days_ahead
        )
        if window_error:
            return window_error
        if not is_on_grid(start, s.work_start_hour, s.work_end_hour, s.slot_minutes):
            return "That time is not a valid slot. Use one listed by check_availability."
        end = start + slot

        with _BOOKING_LOCK:
            try:
                calendar = ctx.google.calendar
                if overlaps(start, end, calendar.busy_intervals(start, end)):
                    return "That slot is no longer free. Please check availability again."
                if calendar.has_upcoming_booking_for(
                    email, now, now + timedelta(days=s.max_days_ahead)
                ):
                    return "That email already has an upcoming meeting booked."
                created = calendar.create_meeting(name, email, start, end, reason)
            except Exception:
                logger.exception("booking failed")
                return "The meeting could not be booked right now. Please try again later."

        meet = created.get("meet") or "not available"
        return (
            f"Meeting booked for {start:%A %Y-%m-%d %H:%M} ({s.timezone}). "
            f"An invitation was sent to {email}. Google Meet link: {meet}"
        )

    @tool("send_cv_pdf")
    def send_cv_pdf() -> str:
        """Send the CV as a PDF document to the person in this chat.
        Call this when the person asks for the CV or resume file."""
        if not s.cv_pdf_drive_file_id:
            return "The CV PDF is not configured."
        try:
            content = ctx.google.drive.download_file(s.cv_pdf_drive_file_id)
            ctx.telegram.send_document(ctx.chat_id, content, "CV.pdf", caption="CV")
        except Exception:
            logger.exception("sending CV PDF failed")
            return "The CV PDF could not be sent right now."
        return "The CV PDF was sent to the person."

    return [check_availability, create_meeting, send_cv_pdf]
