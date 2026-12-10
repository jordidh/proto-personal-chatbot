"""FastAPI entry point: receives Telegram updates and replies through the agent."""

from __future__ import annotations

import asyncio
import hmac
import logging
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request

from app import agent as agent_module
from app.config import get_settings
from app.cv import load_cv
from app.google_services import GoogleServices
from app.guards import RateLimiter
from app.telegram import TelegramClient, TelegramError
from app.tools import ChatContext

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("chatbot")
# httpx logs every request URL at INFO, and Telegram URLs contain the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)

WELCOME = (
    "Hi! I can answer questions about the CV, send you the PDF, and book a work meeting.\n"
    "Just write what you need."
)
RATE_LIMIT_REPLY = "You have reached the message limit for now. Please try again later, or write me on LinkedIn."
TEXT_ONLY_REPLY = "I can only read text messages for now."


@lru_cache(maxsize=1)
def get_telegram() -> TelegramClient:
    return TelegramClient(get_settings().telegram_bot_token)


@lru_cache(maxsize=1)
def get_google() -> GoogleServices:
    return GoogleServices(get_settings())


@lru_cache(maxsize=1)
def get_limiter() -> RateLimiter:
    return RateLimiter(get_settings().rate_limit_per_hour, window_seconds=3600)


@lru_cache(maxsize=1)
def get_memory() -> agent_module.SessionMemory:
    return agent_module.SessionMemory(get_settings().history_turns)


@lru_cache(maxsize=1)
def get_cv_text() -> str:
    return load_cv(get_settings().cv_path)


def check_telegram_connection() -> None:
    """Logs whether the bot token works and what webhook Telegram has registered."""
    telegram = get_telegram()
    try:
        bot = telegram.get_me()
    except TelegramError as exc:
        logger.error("Telegram connection FAILED: %s. Check TELEGRAM_BOT_TOKEN.", exc)
        return
    logger.info("Telegram connection OK: bot @%s (id %s)", bot.get("username"), bot.get("id"))

    try:
        info = telegram.get_webhook_info()
    except TelegramError as exc:
        logger.error("Could not read the Telegram webhook: %s", exc)
        return
    url = info.get("url") or ""
    if not url:
        logger.warning(
            "Telegram webhook is NOT set. Run `python -m scripts.set_webhook <url>` with this server's URL."
        )
        return
    logger.info(
        "Telegram webhook set to %s (pending updates: %s)",
        url,
        info.get("pending_update_count", 0),
    )
    if info.get("last_error_message"):
        logger.warning(
            "Telegram reports a webhook error: %s (last at %s)",
            info["last_error_message"],
            info.get("last_error_date"),
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(check_telegram_connection)
    yield


app = FastAPI(title="CV chatbot", lifespan=lifespan)


def process_message(chat_id: int, text: str | None) -> None:
    """Runs in a background thread so the webhook can answer Telegram immediately."""
    settings = get_settings()
    telegram = get_telegram()
    session = f"tg_{chat_id}"

    try:
        if text is None:
            reply = TEXT_ONLY_REPLY
        elif not get_limiter().allow(session):
            reply = RATE_LIMIT_REPLY
        elif len(text) > settings.max_message_chars:
            reply = f"Please keep messages under {settings.max_message_chars} characters."
        elif text.strip() in ("/start", "/help"):
            reply = WELCOME
        else:
            ctx = ChatContext(
                settings=settings,
                google=get_google(),
                telegram=telegram,
                chat_id=chat_id,
            )
            reply = agent_module.answer(session, text, ctx, get_cv_text(), get_memory())
        telegram.send_message(chat_id, reply)
        logger.info("reply sent to chat %s", chat_id)
    except Exception:
        logger.exception("failed to handle message for session %s", session)
        try:
            telegram.send_message(chat_id, agent_module.FALLBACK_REPLY)
        except Exception:
            logger.exception("failed to send fallback reply")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request, background_tasks: BackgroundTasks) -> dict:
    settings = get_settings()
    provided = request.headers.get("x-telegram-bot-api-secret-token", "")
    if not hmac.compare_digest(provided, settings.telegram_webhook_secret):
        raise HTTPException(status_code=403, detail="invalid secret token")

    update = await request.json()
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return {"ok": True}

    text = message.get("text") if "text" in message else None
    logger.info("update received from chat %s (%s)", chat_id, "text" if text is not None else "non-text")
    background_tasks.add_task(process_message, chat_id, text)
    return {"ok": True}
