# Setup and deployment

Telegram chatbot that answers from your CV, sends your CV PDF, and books work meetings
in Google Calendar. Stack: FastAPI, CrewAI, Google Calendar and Drive APIs, Docker, Railway.

## 1. Telegram bot

1. In Telegram, open @BotFather and send `/newbot`. Copy the token it gives you.
2. Choose any random secret for the webhook (letters, digits, `_` and `-`), for example
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## 2. Google (Calendar and Drive)

1. In Google Cloud Console, create a project and enable the **Google Calendar API** and the
   **Google Drive API**.
2. Under "OAuth consent screen", set up an external app and add your own Google account
   as a test user.
3. Under "Credentials", create an **OAuth client ID** of type **Desktop app**. Download the
   JSON and save it as `credentials.json` in the project root.
4. Generate the token on your own computer. Run the commands from the **project root**
   (the folder that contains `app/` and `scripts/`):

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python -m scripts.google_auth
   ```

   The `source .venv/bin/activate` line matters. The packages are installed inside `.venv`, so
   run the script from that activated environment. A plain `python3` (for example
   `/usr/bin/python3`) does not have them and fails with
   `ModuleNotFoundError: No module named 'google_auth_oauthlib'`. Your prompt shows `(.venv)`
   when the environment is active. If you open a new terminal, activate it again.

   Use `python -m scripts.google_auth`, not `python scripts/google_auth.py`. The script imports
   the project's own `app` package, and `python -m` from the root puts that folder on the import
   path. Running the file directly fails with `ModuleNotFoundError: No module named 'app'`.
   There is no extra library to install for this: `app` is part of this repository, and the
   OAuth library it needs (`google-auth-oauthlib`) is already in `requirements.txt`.

   The browser opens Google's consent screen. Sign in with your account and allow access.
   This creates `token.json`. Keep it and `credentials.json` private; never commit them.

   If the browser shows **"Access blocked: this app's request is not valid"**, the
   `credentials.json` is the wrong type. Check that the file has an `"installed"` key at the top
   level. A file with a `"web"` key is a Web application client, which this script cannot use.
   Delete it, create a new **Desktop app** OAuth client as in step 3, and run the script again.

   If the page says **"Error 403: access_denied"**, the Google account you are signing in with
   is not allowed to use the app. While the OAuth consent screen is in **Testing** mode, only
   listed test users can sign in. In Google Cloud Console, open **Google Auth Platform → Audience**
   (or **APIs & Services → OAuth consent screen**), find **Test users**, click **Add users**, add
   the exact Google account you will sign in with, and save. Then run the script again.
5. Upload your CV PDF to Google Drive. Copy its file ID from the URL
   (`https://drive.google.com/file/d/<FILE_ID>/view`).

## 3. Your CV

Replace the placeholders in `data/cv.md` with your real CV, in Markdown. The assistant
answers experience questions only from this file.

## 4. LLM key

The app uses Claude (Anthropic) by default. Create an API key in the Anthropic Console and
set `ANTHROPIC_API_KEY`. `LLM_MODEL` defaults to `anthropic/claude-sonnet-5-5`; you only need to
set it to use another model, for example `anthropic/claude-haiku-5-5` (cheaper) or a model from
another provider such as `gemini/gemini-2.0-flash` (with `GEMINI_API_KEY`). Set a monthly
spending limit in the provider's dashboard.

## 5. Local run (optional)

Copy `.env.example` to `.env`, fill it in, then:

```bash
pip install -r requirements-dev.txt
python -m pytest
uvicorn app.main:app --reload --port 8000
```

Telegram cannot reach `localhost`, so local runs only exercise the API. Test the bot after
deploying.

## 6. Deploy on Railway

1. Push this repository to GitHub.
2. In Railway, create a new project from the GitHub repo. It detects the `Dockerfile` and builds it.
3. In the service's **Variables** tab, add:

   | Variable | Value |
   | --- | --- |
   | `TELEGRAM_BOT_TOKEN` | token from BotFather |
   | `TELEGRAM_WEBHOOK_SECRET` | the random secret you chose |
   | `ANTHROPIC_API_KEY` | your Anthropic API key |
   | `LLM_MODEL` | optional; defaults to `anthropic/claude-sonnet-5-5` |
   | `GOOGLE_TOKEN_JSON` | the **entire contents** of `token.json` on one line |
   | `CV_PDF_DRIVE_FILE_ID` | the Drive file ID of your CV PDF |
   | `TIMEZONE` | e.g. `Europe/Madrid` |

   Optional settings (working hours, rate limit, message length) are listed in `.env.example`.
4. In **Settings → Networking**, generate a public domain.
5. Register the Telegram webhook. Run this on your computer with the variables set:

   ```bash
   TELEGRAM_BOT_TOKEN=... TELEGRAM_WEBHOOK_SECRET=... \
     python -m scripts.set_webhook https://<your-app>.up.railway.app
   ```

6. Open your bot in Telegram and send `/start`, then a question about your experience.

   Check the logs in Railway (**Deployments → View logs**). At startup you should see
   `Telegram connection OK: bot @<name>` and `Telegram webhook set to ...`. If you see
   `Telegram connection FAILED`, check `TELEGRAM_BOT_TOKEN`. For each message you should see
   `update received from chat ...` and then `reply sent to chat ...`. A failed reply is logged
   as an error with Telegram's own description.

Check `https://<your-app>.up.railway.app/health` for `{"status":"ok"}`.

## How it works

- **Messages:** Telegram posts each message to `/telegram/webhook`. The request is checked
  against the secret token, then answered in the background.
- **Conversation memory:** the last `HISTORY_TURNS` exchanges per chat are kept in memory.
  They reset when the service restarts.
- **Booking rules:** 30-minute slots, Monday to Friday, 09:00–18:00 (configurable); at least
  24 hours of notice; at most 15 days ahead; one active booking per email address; the slot is
  re-checked for conflicts right before the event is created. Event titles and details are never
  shown to the chat, only free or busy time.
- **Abuse protection:** `RATE_LIMIT_PER_HOUR` messages per chat (default 20); messages over
  `MAX_MESSAGE_CHARS` (default 800) are rejected before the LLM is called; `LLM_MAX_TOKENS`
  caps reply length.

## Differences from the README plan

- **Telegram webhook and Cloudflare:** Telegram is the caller, so Cloudflare rate-limit rules
  on the webhook path would also count Telegram's traffic. The per-chat limit in the app is the
  protection used instead. Cloudflare is still an option for any future web chat.
- **OTP verification:** not implemented. The README lists it as one of two options; this version
  uses the other one, one active booking per email address.
- **WhatsApp:** not implemented. The code is structured around Telegram only.
- **Start command:** the README mentions `uvicorn main:app`. The app lives in the `app/` package,
  so the command is `uvicorn app.main:app`.
- **Scope note for Calendar:** if `check_availability` returns an authorization error, regenerate
  `token.json` with `python -m scripts.google_auth` (from the project root). The scopes are defined in `app/google_services.py`.
