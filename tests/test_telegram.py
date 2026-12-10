import logging

import httpx
import pytest

from app import main
from app.telegram import TelegramClient, TelegramError

TOKEN = "123:SECRET-TOKEN"


def _client(handler):
    return TelegramClient(TOKEN, http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_get_me_returns_bot_info():
    client = _client(lambda r: httpx.Response(200, json={"ok": True, "result": {"username": "bot"}}))
    assert client.get_me() == {"username": "bot"}


def test_api_error_uses_telegram_description_and_hides_token():
    client = _client(
        lambda r: httpx.Response(401, json={"ok": False, "description": "Unauthorized"})
    )
    with pytest.raises(TelegramError) as info:
        client.get_me()
    assert "Unauthorized" in str(info.value)
    assert "401" in str(info.value)
    assert TOKEN not in str(info.value)


def test_network_error_hides_token():
    def handler(request):
        raise httpx.ConnectError("cannot connect to " + str(request.url), request=request)

    client = _client(handler)
    with pytest.raises(TelegramError) as info:
        client.send_message(1, "hi")
    assert TOKEN not in str(info.value)
    assert info.value.__cause__ is None


def test_ok_false_with_200_is_an_error():
    client = _client(lambda r: httpx.Response(200, json={"ok": False, "description": "bad"}))
    with pytest.raises(TelegramError, match="bad"):
        client.set_webhook("https://x/telegram/webhook", "s")


def test_startup_check_logs_success_and_webhook(monkeypatch, caplog):
    class Fake:
        def get_me(self):
            return {"username": "mybot", "id": 9}

        def get_webhook_info(self):
            return {"url": "https://app.example/telegram/webhook", "pending_update_count": 0}

    monkeypatch.setattr(main, "get_telegram", lambda: Fake())
    with caplog.at_level(logging.INFO, logger="chatbot"):
        main.check_telegram_connection()
    text = caplog.text
    assert "Telegram connection OK: bot @mybot" in text
    assert "Telegram webhook set to https://app.example/telegram/webhook" in text


def test_startup_check_logs_failure(monkeypatch, caplog):
    class Fake:
        def get_me(self):
            raise TelegramError("getMe failed: HTTP 401: Unauthorized")

    monkeypatch.setattr(main, "get_telegram", lambda: Fake())
    with caplog.at_level(logging.INFO, logger="chatbot"):
        main.check_telegram_connection()
    assert "Telegram connection FAILED" in caplog.text
    assert "Unauthorized" in caplog.text


def test_startup_check_warns_when_webhook_missing(monkeypatch, caplog):
    class Fake:
        def get_me(self):
            return {"username": "mybot", "id": 9}

        def get_webhook_info(self):
            return {"url": ""}

    monkeypatch.setattr(main, "get_telegram", lambda: Fake())
    with caplog.at_level(logging.INFO, logger="chatbot"):
        main.check_telegram_connection()
    assert "webhook is NOT set" in caplog.text
