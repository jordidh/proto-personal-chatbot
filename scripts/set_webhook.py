"""Point the Telegram bot at your deployed server.

Usage:
  TELEGRAM_BOT_TOKEN=... TELEGRAM_WEBHOOK_SECRET=... \
    python -m scripts.set_webhook https://your-app.up.railway.app

Run it once after each deployment that changes the public URL.
"""

from __future__ import annotations

import json
import os
import sys

from app.telegram import TelegramClient, TelegramError


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.set_webhook <https://your-host>")

    base_url = sys.argv[1].rstrip("/")
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET")
    if not token or not secret:
        sys.exit("TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET must be set")
    if not base_url.startswith("https://"):
        sys.exit("The webhook URL must use https://")

    telegram = TelegramClient(token)
    url = f"{base_url}/telegram/webhook"
    try:
        bot = telegram.get_me()
        print(f"Telegram connection OK: bot @{bot.get('username')}")
        telegram.set_webhook(url, secret)
        info = telegram.get_webhook_info()
    except TelegramError as exc:
        sys.exit(f"Telegram connection FAILED: {exc}")

    print(f"Webhook set to {url}")
    print(json.dumps(info, indent=2))
    if info.get("url") != url:
        sys.exit("Warning: Telegram reports a different webhook URL than the one set.")
    if info.get("last_error_message"):
        print(f"Warning: Telegram reports a webhook error: {info['last_error_message']}")


if __name__ == "__main__":
    main()
