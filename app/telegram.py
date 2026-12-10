"""Minimal Telegram Bot API client."""

from __future__ import annotations

import httpx

API_BASE = "https://api.telegram.org"
MAX_TEXT_CHARS = 4096


class TelegramClient:
    def __init__(self, token: str, http: httpx.Client | None = None) -> None:
        self._token = token
        self._http = http or httpx.Client(timeout=30)

    def _url(self, method: str) -> str:
        return f"{API_BASE}/bot{self._token}/{method}"

    def send_message(self, chat_id: int, text: str) -> None:
        response = self._http.post(
            self._url("sendMessage"),
            json={"chat_id": chat_id, "text": text[:MAX_TEXT_CHARS]},
        )
        response.raise_for_status()

    def send_document(
        self, chat_id: int, content: bytes, filename: str, caption: str | None = None
    ) -> None:
        data: dict[str, str] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption
        response = self._http.post(
            self._url("sendDocument"),
            data=data,
            files={"document": (filename, content, "application/pdf")},
            timeout=60,
        )
        response.raise_for_status()

    def set_webhook(self, url: str, secret_token: str) -> dict:
        response = self._http.post(
            self._url("setWebhook"),
            json={
                "url": url,
                "secret_token": secret_token,
                "allowed_updates": ["message"],
            },
        )
        response.raise_for_status()
        return response.json()
