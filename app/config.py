"""Runtime configuration, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _env_int(name: str, default: int) -> int:
    value = _env(name)
    return int(value) if value is not None else default


@dataclass(frozen=True)
class Settings:
    # Telegram
    telegram_bot_token: str
    telegram_webhook_secret: str

    # LLM (any model string CrewAI/LiteLLM understands, e.g. "anthropic/claude-sonnet-5-5",
    # "gpt-4o-mini", "gemini/gemini-2.0-flash")
    llm_model: str
    llm_max_tokens: int

    # Google
    google_token_json: str | None
    google_token_file: str
    google_calendar_id: str
    cv_pdf_drive_file_id: str | None

    # Scheduling rules
    timezone: str
    work_start_hour: int
    work_end_hour: int
    slot_minutes: int
    min_notice_hours: int
    max_days_ahead: int

    # Abuse protection
    rate_limit_per_hour: int
    max_message_chars: int

    # Content
    cv_path: str
    history_turns: int


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    telegram_token = _env("TELEGRAM_BOT_TOKEN")
    webhook_secret = _env("TELEGRAM_WEBHOOK_SECRET")
    if not telegram_token or not webhook_secret:
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET must be set")

    return Settings(
        telegram_bot_token=telegram_token,
        telegram_webhook_secret=webhook_secret,
        llm_model=_env("LLM_MODEL", "anthropic/claude-sonnet-5-5"),
        llm_max_tokens=_env_int("LLM_MAX_TOKENS", 350),
        google_token_json=_env("GOOGLE_TOKEN_JSON"),
        google_token_file=_env("GOOGLE_TOKEN_FILE", "token.json"),
        google_calendar_id=_env("GOOGLE_CALENDAR_ID", "primary"),
        cv_pdf_drive_file_id=_env("CV_PDF_DRIVE_FILE_ID"),
        timezone=_env("TIMEZONE", "Europe/Madrid"),
        work_start_hour=_env_int("WORK_START_HOUR", 9),
        work_end_hour=_env_int("WORK_END_HOUR", 18),
        slot_minutes=_env_int("SLOT_MINUTES", 30),
        min_notice_hours=_env_int("MIN_NOTICE_HOURS", 24),
        max_days_ahead=_env_int("MAX_DAYS_AHEAD", 15),
        rate_limit_per_hour=_env_int("RATE_LIMIT_PER_HOUR", 20),
        max_message_chars=_env_int("MAX_MESSAGE_CHARS", 800),
        cv_path=_env("CV_PATH", "data/cv.md"),
        history_turns=_env_int("HISTORY_TURNS", 10),
    )
