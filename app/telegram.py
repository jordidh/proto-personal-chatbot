"""Minimal Telegram Bot API client."""

from __future__ import annotations

import httpx

API_BASE = "https://api.telegram.org"
MAX_TEXT_CHARS = 4096


class TelegramError(Exception):
    """A Bot API call failed. The message never contains the bot token."""


class TelegramClient:
    def __init__(self, token: str, http: httpx.Client | None = None) -> None:
        self._token = token
        self._http = http or httpx.Client(timeout=30)

    def _url(self, method: str) -> str:
        return f"{API_BASE}/bot{self._token}/{method}"

    def _call(self, method: str, **kwargs) -> dict:
        """Calls one Bot API method and returns its "result".

        Errors are raised as TelegramError with Telegram's own description. The original
        httpx exception is not chained, because its message includes the token-bearing URL.
        """
        try:
            response = self._http.post(self._url(method), **kwargs)
        except httpx.HTTPError as exc:
            raise TelegramError(f"{method}: network error ({type(exc).__name__})") from None

        try:
            data = response.json()
        except ValueError:
            data = {}
        if not response.is_success or not data.get("ok", False):
            description = data.get("description") or response.reason_phrase
            raise TelegramError(f"{method} failed: HTTP {response.status_code}: {description}")
        return data.get("result", {})

    def get_me(self) -> dict:
        return self._call("getMe")

    def get_webhook_info(self) -> dict:
        return self._call("getWebhookInfo")

    def send_message(self, chat_id: int, text: str) -> None:
        self._call("sendMessage", json={"chat_id": chat_id, "text": text[:MAX_TEXT_CHARS]})

    def send_document(
        self, chat_id: int, content: bytes, filename: str, caption: str | None = None
    ) -> None:
        data: dict[str, str] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption
        self._call(
            "sendDocument",
            data=data,
            files={"document": (filename, content, "application/pdf")},
            timeout=60,
        )

    def set_webhook(self, url: str, secret_token: str) -> dict:
        return self._call(
            "setWebhook",
            json={
                "url": url,
                "secret_token": secret_token,
                "allowed_updates": ["message"],
            },
        )
