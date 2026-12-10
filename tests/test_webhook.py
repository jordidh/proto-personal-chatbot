from fastapi.testclient import TestClient

from app import agent as agent_module
from app import main


class FakeTelegram:
    def __init__(self):
        self.sent: list[tuple[int, str]] = []

    def send_message(self, chat_id, text):
        self.sent.append((chat_id, text))


def _update(text=None, chat_id=42):
    message = {"chat": {"id": chat_id}}
    if text is not None:
        message["text"] = text
    return {"update_id": 1, "message": message}


def _client(monkeypatch, answer_reply="Sure, here it is."):
    fake = FakeTelegram()
    monkeypatch.setattr(main, "get_telegram", lambda: fake)
    monkeypatch.setattr(main, "get_cv_text", lambda: "CV TEXT")
    calls = []

    def fake_answer(session, text, ctx, cv_text, memory):
        calls.append((session, text, cv_text))
        return answer_reply

    monkeypatch.setattr(agent_module, "answer", fake_answer)
    return TestClient(main.app), fake, calls


def _post(client, body, secret="s3cret"):
    return client.post(
        "/telegram/webhook",
        json=body,
        headers={"X-Telegram-Bot-Api-Secret-Token": secret},
    )


def test_rejects_wrong_secret(monkeypatch):
    client, fake, calls = _client(monkeypatch)
    response = _post(client, _update("hi"), secret="wrong")
    assert response.status_code == 403
    assert fake.sent == [] and calls == []


def test_rejects_missing_secret(monkeypatch):
    client, _, calls = _client(monkeypatch)
    response = client.post("/telegram/webhook", json=_update("hi"))
    assert response.status_code == 403
    assert calls == []


def test_text_message_goes_through_agent_and_is_replied(monkeypatch):
    client, fake, calls = _client(monkeypatch)
    response = _post(client, _update("What is your experience?", chat_id=7))
    assert response.status_code == 200
    assert calls == [("tg_7", "What is your experience?", "CV TEXT")]
    assert fake.sent == [(7, "Sure, here it is.")]


def test_start_command_does_not_call_agent(monkeypatch):
    client, fake, calls = _client(monkeypatch)
    _post(client, _update("/start"))
    assert calls == []
    assert fake.sent and fake.sent[0][0] == 42


def test_non_text_message_gets_text_only_reply(monkeypatch):
    client, fake, calls = _client(monkeypatch)
    _post(client, _update(None))
    assert calls == []
    assert "text" in fake.sent[0][1].lower()


def test_too_long_message_is_rejected_without_agent(monkeypatch):
    client, fake, calls = _client(monkeypatch)
    _post(client, _update("x" * 801))
    assert calls == []
    assert "800" in fake.sent[0][1]


def test_rate_limit_blocks_after_quota(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_HOUR", "2")
    client, fake, calls = _client(monkeypatch)
    for _ in range(3):
        _post(client, _update("hello"))
    assert len(calls) == 2
    assert fake.sent[-1][1] == main.RATE_LIMIT_REPLY


def test_update_without_message_is_ignored(monkeypatch):
    client, fake, calls = _client(monkeypatch)
    response = _post(client, {"update_id": 5, "edited_message": {"chat": {"id": 1}}})
    assert response.status_code == 200
    assert calls == [] and fake.sent == []


def test_health(monkeypatch):
    client, _, _ = _client(monkeypatch)
    assert client.get("/health").json() == {"status": "ok"}
