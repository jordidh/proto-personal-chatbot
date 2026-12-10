"""Google Calendar and Drive access.

Authentication uses an OAuth token generated locally (see scripts/google_auth.py).
The token JSON is either read from a file or from the GOOGLE_TOKEN_JSON env var,
so it can be stored as a secret on a cloud host without a browser login.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import Settings
from app.scheduling import Interval

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.freebusy",
    "https://www.googleapis.com/auth/drive.readonly",
]


def load_credentials(settings: Settings) -> Credentials:
    if settings.google_token_json:
        creds = Credentials.from_authorized_user_info(
            json.loads(settings.google_token_json), SCOPES
        )
    else:
        creds = Credentials.from_authorized_user_file(settings.google_token_file, SCOPES)

    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            raise RuntimeError("Google credentials are invalid; regenerate the token")
    return creds


def _parse_rfc3339(value: str) -> datetime:
    return datetime.fromisoformat(value)


class CalendarClient:
    def __init__(self, credentials: Credentials, calendar_id: str, tz: ZoneInfo) -> None:
        self._service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        self._calendar_id = calendar_id
        self._tz = tz

    def busy_intervals(self, start: datetime, end: datetime) -> list[Interval]:
        """Busy blocks only. Event titles and details are never returned."""
        body = {
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "timeZone": str(self._tz),
            "items": [{"id": self._calendar_id}],
        }
        response = self._service.freebusy().query(body=body).execute()
        calendar = response["calendars"][self._calendar_id]
        if calendar.get("errors"):
            raise RuntimeError(f"Calendar freebusy error: {calendar['errors']}")
        return [
            (_parse_rfc3339(block["start"]), _parse_rfc3339(block["end"]))
            for block in calendar.get("busy", [])
        ]

    def has_upcoming_booking_for(self, email: str, now: datetime, until: datetime) -> bool:
        email = email.lower()
        page_token = None
        while True:
            response = (
                self._service.events()
                .list(
                    calendarId=self._calendar_id,
                    timeMin=now.isoformat(),
                    timeMax=until.isoformat(),
                    singleEvents=True,
                    pageToken=page_token,
                    fields="items(status,attendees(email,self)),nextPageToken",
                )
                .execute()
            )
            for event in response.get("items", []):
                if event.get("status") == "cancelled":
                    continue
                for attendee in event.get("attendees", []):
                    if not attendee.get("self") and attendee.get("email", "").lower() == email:
                        return True
            page_token = response.get("nextPageToken")
            if not page_token:
                return False

    def create_meeting(
        self,
        name: str,
        email: str,
        start: datetime,
        end: datetime,
        reason: str,
    ) -> dict[str, str | None]:
        """Create the event, add a Google Meet link and email the invitation."""
        body = {
            "summary": f"Meeting with {name}",
            "description": f"Reason: {reason}\nBooked through the CV chatbot.",
            "start": {"dateTime": start.isoformat(), "timeZone": str(self._tz)},
            "end": {"dateTime": end.isoformat(), "timeZone": str(self._tz)},
            "attendees": [{"email": email, "displayName": name}],
            "conferenceData": {
                "createRequest": {
                    "requestId": uuid.uuid4().hex,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        }
        event = (
            self._service.events()
            .insert(
                calendarId=self._calendar_id,
                body=body,
                conferenceDataVersion=1,
                sendUpdates="all",
            )
            .execute()
        )
        return {
            "id": event.get("id"),
            "link": event.get("htmlLink"),
            "meet": event.get("hangoutLink"),
        }


class DriveClient:
    def __init__(self, credentials: Credentials) -> None:
        self._service = build("drive", "v3", credentials=credentials, cache_discovery=False)

    def download_file(self, file_id: str) -> bytes:
        return self._service.files().get_media(fileId=file_id).execute()


class GoogleServices:
    """Builds the Google clients once, on first use."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._tz = ZoneInfo(settings.timezone)
        self._credentials: Credentials | None = None
        self._calendar: CalendarClient | None = None
        self._drive: DriveClient | None = None

    @property
    def credentials(self) -> Credentials:
        if self._credentials is None:
            self._credentials = load_credentials(self._settings)
        return self._credentials

    @property
    def calendar(self) -> CalendarClient:
        if self._calendar is None:
            self._calendar = CalendarClient(
                self.credentials, self._settings.google_calendar_id, self._tz
            )
        return self._calendar

    @property
    def drive(self) -> DriveClient:
        if self._drive is None:
            self._drive = DriveClient(self.credentials)
        return self._drive
