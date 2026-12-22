# PERSONAL CHATBOT

## What do I want to do?

Build a chatbot connected to mobile messaging that can answer with personal information (CV) and allow scheduling work meetings.

---

## What do I need?

Combine a language model (LLM) with document search (RAG) and API/tool connections to your calendar and messaging channel (web, WhatsApp or Telegram).
A platform to deploy the solution on (n8n, Make, Google Cloud Run, Railway, ...).

---

## How can I do it?

### Possible implementation options

| Approach | Main Tools | Setup Time | Control and Customization | Approximate Cost |
| --- | --- | --- | --- | --- |
| 1. No-Code / Visual | n8n or Make + OpenAI/Gemini API + Google Calendar | ~2-3 hours | Medium-High (visual flows, easy to maintain) | ~0-20 €/month (self-hosted or basic plan) |
| 2. Chatbot Platform | Botpress or Voiceflow + Make/Zapier | ~1-2 hours | Medium (ready-made web interface, embeddable) | ~0-25 €/month (depending on message volume) |
| 3. Custom Code (Python) | FastAPI + CrewAI / LangGraph + Google Calendar API | ~1-2 days | Maximum (full control over security, RAG and logic) | ~5-15 €/month (server + LLM API usage) |

### Architecture

#### 1. Knowledge Base (Your CV)

The chatbot must answer strictly based on your data:

- CV in structured text (Markdown) so the model understands it perfectly.
- Sending the PDF file: Set up a specific tool or action (send_cv_pdf). When the person asks for the document, the bot will not only reply with text, but will also deliver the direct download link (hosted on Google Drive with read permissions, or on a static server) or attach the file directly if the channel (such as Telegram or WhatsApp) allows it.

#### 2. Google Calendar Integration (Availability and Booking)

The bot needs two tools connected to the Google Calendar API:

- check_availability(start_date, end_date): Reads your busy events (without exposing their private details) and returns only the free slots within your working hours (for example, Monday to Friday from 9:00 to 18:00, in 30-minute blocks).
- create_meeting(name, email, date_time, reason): Creates the event in your calendar, automatically adds a Google Meet link and sends the invitation by email to the person.

#### 3. System Instructions (System Prompt and Rules)

Define the assistant's behavior with strict rules to avoid hallucinations or bad bookings:

- Role and tone: Respond directly, professionally and concisely in the language the person speaks to you (Catalan, Spanish or English).
- Document restriction: Answer questions about professional experience based exclusively on the text of the provided CV. If asked for a detail that is not in it, say so and offer to schedule a meeting to discuss it.
- Booking protocol: Before confirming a meeting, always require three pieces of information: the person's name, their email address and a brief reason for the meeting.

#### 4. Interface Channel (Where people will talk to the bot)

- Personal website / Portfolio: A chat widget embedded in your page or linked directly from your LinkedIn profile.
- Telegram / WhatsApp: Ideal if you want to share a direct link (e.g. t.me/your_bot) so recruiters or clients can chat from their phone and receive the PDF instantly.

Costs and technical requirements:

| Channel | Usage and Maintenance Cost | Setup Requirements | Sending the PDF |
| --- | --- | --- | --- |
| Telegram | 0 € (completely free, with no message limits) | Only requires creating the bot with @BotFather and getting a token (2 minutes). No dedicated phone number needed. | Sends the PDF file directly in the chat natively as an attached document. |
| WhatsApp | ~0–5 €/month (0 € up to 1,000 reply messages/month via Meta Cloud API + cost of a dedicated line/SIM) | Requires a Meta for Developers account, an exclusive phone number (not linked to a personal WhatsApp) and a public HTTPS webhook. | Sends the PDF as an attached document via API or provides the direct download link. |

### Workflow

The ideal structure follows a single-adapter pattern to keep the conversation memory (the sessionId) separate per user and channel (e.g. tg_123456 and wa_34600112233):

1. Input Layer (Triggers / Webhooks):
  1.1. Telegram: Telegram Trigger node (in n8n) or Bot API webhook.
  1.2. WhatsApp: WhatsApp Trigger node (in n8n) or Meta Cloud API webhook.
2. Message Normalization:
  2.1. An intermediate step extracts three standard variables from either channel: channel (telegram or whatsapp), user_id (to keep the conversation thread and apply rate limits) and message_text.
3. Intelligent Core (Agent + Tools):
  3.1. The agent receives the normalized text, consults the structured text of your CV and decides whether it needs to call any of the tools: check_availability, create_meeting or send_cv_pdf.
4. Output Layer (Response Router):
  4.1. Depending on the channel value, the response is returned through the Telegram or WhatsApp sending node. If the agent has triggered the action to send the CV, it dispatches the PDF file through the corresponding channel.

### Security

When you expose an n8n *webhook* or public chat to the internet without barriers, any bot or malicious user can send hundreds of requests within seconds, consuming your AI model API balance and overloading your Google Calendar.
To protect the system in layers (from the network down to the flow's internal logic), apply these measures ordered from most effective to most specific:

#### 1. Network and Proxy Layer (The main barrier in front of n8n)

The most efficient approach is to stop the attack before it executes even a single n8n node (so you don't waste server resources or LLM calls):

- **Cloudflare (Recommended and free):** If your n8n is behind your own domain, route the traffic through Cloudflare and enable two rules:
  - **Rate Limiting:** Set up a rule on the webhook path (e.g. `/webhook/chat`) that blocks any IP address making more than **10 or 15 requests per minute**.
  - **Bot Fight Mode:** Automatically filters automated traffic and known scrapers.
- **Nginx / Traefik (If you self-host with Docker):** Add the `limit_req_zone` directive to your reverse proxy to limit requests per IP (for example, `rate=10r/m` with a small burst margin).

#### 2. Control Layer Inside the n8n Flow

If you cannot put a proxy in front of n8n, or you want finer control per user session, implement a counter inside the same *workflow*:

- **Rate control with Redis or n8n Data Tables:**
  1. Right after the trigger node (**Chat Trigger** or **Webhook**), extract the session identifier (`sessionId`) or the IP from the header (`x-forwarded-for`).
  2. Query a fast database (such as **Redis**, **Supabase** or n8n's native **Data Tables**) for how many requests this user has made in the last hour.
  3. Add an **IF** node: if the limit is exceeded (for example, **20 messages per session/hour**), return a static message directly (*"You have reached the query limit. If you'd like, schedule a meeting or write to me on LinkedIn"*) without calling the AI agent.
- **Message length validation:** Add a check before the agent that rejects any input exceeding **500–800 characters**. This prevents someone from sending huge texts to exhaust your input *tokens*.

#### 3. Protecting the Booking Action (Google Calendar)

An abusive user could try to fill your calendar with fake meetings. To prevent this:

- **Email verification before scheduling:** Instead of creating the event directly in the calendar, have the flow first send a **4- or 6-digit OTP code** to the email address the user provided (using the Gmail/SMTP node), or limit it to **1 active booking per email address** by checking beforehand whether a future event with that guest already exists.
- **Bounded time window:** Limit the availability and booking tool so it only accepts appointments with a minimum of **24 hours' notice** and a maximum of **15 days ahead**.

### 4. Security Limits at the LLM Provider

As a final safety net to avoid financial surprises if all of the above fails:

- **Monthly spending limit (Hard Limit):** Set a maximum monthly billing limit (for example, 5 € or 10 €) directly in the API provider's dashboard (Google AI Studio / GCP or OpenAI). If an abnormal spike occurs, the API is automatically cut off once the cap is reached.
- **Output token limit (`max_tokens`):** Configure the AI model node in n8n with a maximum of **300–400 response *tokens*** so replies are always brief and controlled.

If you use n8n's native **Chat Trigger** embedded in a website, you can also enable the **Allowed Origins (CORS)** restriction in the node's options, entering only your personal website's domain. This prevents third parties from calling the chat from other pages.

---

## Deployment with Custom Code

To keep option 3 (the Python backend with **FastAPI (a high-performance Python web framework for building APIs using standard Python type hints) + CrewAI/LangGraph**) always running 24/7 and ready to respond instantly without needing to keep your computer on, you need to host it on a cloud service that runs containers or persistent processes.

Since a chatbot receives occasional requests (when someone visits your profile and starts a conversation) and spends a lot of time idle, the goal is to combine **continuous availability** with **very low or zero cost**.

### Comparison of Recommended Platforms

| Platform | Service Type | Estimated Cost | Cold Start | Ease of Setup |
| --- | --- | --- | --- | --- |
| **1. Railway** | PaaS (Containers / Git) | ~0–5 $/month (Hobby plan) | **None** (always on) | **Very high** (connect GitHub and deploy) |
| **2. Render** | PaaS (Web Services) | Free (with sleep) / 7 $/month (24/7) | ~30 seconds on the free plan; **None** on the 7 $ plan | **Very high** (automatic deployment from Git) |
| **3. Google Cloud Run** | Serverless (Containers) | ~0–2 €/month (pay only for usage) | ~2–4 seconds (or 0 if you keep 1 minimum instance) | Medium (requires a `Dockerfile` and gcloud CLI) |
| **4. VPS (Hetzner / DigitalOcean)** | Virtual Server (Linux) | ~4–6 €/month | **None** (dedicated machine 24/7) | Medium-Low (you configure Docker, Nginx and SSL yourself) |

#### 1. Railway (The fastest and most frictionless option)

If your code is in a private GitHub repository, **Railway** detects your Python project or your `Dockerfile`, packages it and keeps it running 24/7 without going to sleep.

- **Advantages:** It never sleeps (instant response to the first chat message), includes secure environment variable management (to store your Google Calendar and AI model API keys) and gives you a ready-to-use HTTPS domain right away.
- **Cost:** The *Hobby* plan costs 5 $/month and includes 5 $ of usage credit; for a résumé chatbot with moderate traffic, you will rarely exceed this base amount.

#### 2. Google Cloud Run (The most economical option, integrated with Google)

Since you already use **Google Calendar** (and probably the Gemini or Vertex AI API), deploying your container to **Cloud Run** keeps all the infrastructure within the same Google Cloud account.

- **Advantages:** It scales to zero when nobody talks to the bot (almost 0 € cost within GCP's monthly free tier) and starts in a few seconds when an HTTP request arrives at the *webhook* or the FastAPI endpoint.
- **Security:** You can manage calendar credentials through a *Service Account* or **Secret Manager** without uploading sensitive JSON files to the repository.

#### 3. Budget VPS with Docker (Hetzner CX22 or DigitalOcean)

If you plan to host more projects in the future (for example, running your Python chatbot, a Redis database for rate limiting and even an n8n instance on the same server), your own virtual server is the most cost-effective solution in the long run.

- **Advantages:** For about 4.50 €/month you get a Linux machine with a fixed IP where you launch services with `docker-compose up -d` and use **Caddy** or **Nginx** to manage HTTPS certificates automatically.

### Key Requirements for Deployment

Regardless of the platform you choose, to take option 3 to production you need to include these three elements in the project:

1. **A lightweight `Dockerfile`:** Packages the application using a base image such as `python:3.11-slim` and starts the web server with `uvicorn main:app --host 0.0.0.0 --port 8000`.
2. **Browserless Google Calendar authentication:** On a cloud server no pop-up window opens to sign in to Google. You must generate the `token.json` file (with the OAuth2 `refresh_token`) first on your local computer and load its contents as an **environment variable** on the server so the bot can renew access indefinitely.
3. **Static hosting of the PDF:** Your code does not need to serve the heavy binary file every time; you can store the CV PDF on Google Drive with public read permissions (direct download link) or serve it from FastAPI's `/static` folder.

### Approximate Cost of the WhatsApp Connection

#### 1. Meta Rates (Direct WhatsApp Cloud API)

Meta does not charge any monthly setup or maintenance fee for using its direct API; instead, it bills per delivered message according to the category:

| Message Category | When it applies to your chatbot | Cost in Spain (excl. VAT) |
| --- | --- | --- |
| **Service** | Bot replies within 24 hours after a user-initiated message (questions about your profile, sending the PDF, proposing time slots). | **0.00 €** for the first **1,000 messages/month**; then ~0.0166 €/message. |
| **Utility** | Automated confirmations or reminders outside the 24-hour window (e.g. a reminder for tomorrow's meeting). | ~0.0166 € per message. |
| **Authentication** | Sending OTP verification codes for security. | ~0.0166 € per message. |
| **Marketing** | Proactive promotional messages (does not apply to your use case). | ~0.0585 € per message. |

> **In practice:** Since in your chatbot the person (recruiter or client) initiates the conversation and the bot replies within the following 24 hours, all these exchanges count as **Service** messages. With 1,000 free messages per month per number, Meta's cost will most likely be **0 € per month**.

#### 2. Cost of the Intermediary or Connector (BSP)

To link your WhatsApp number with n8n or your Python backend (FastAPI), you have two options with very different costs:

- **Option A — Direct connection with Meta Cloud API (0 €/month):**
  - By setting up a free app in *Meta for Developers* and connecting the *webhook* directly to your **n8n** (which has a native WhatsApp Business Cloud node) or to **FastAPI**, you pay no extra commission.
  - *Requirement:* You must use a dedicated phone number (a prepaid SIM or eSIM of ~5–10 € or a virtual number) that is not linked to a personal WhatsApp or WhatsApp Business app on a mobile phone.

- **Option B — Intermediary providers (BSP) such as Twilio, 360dialog or ManyContacts:**
  - **Twilio:** Charges per usage (~0.005 $ per incoming or outgoing message) on top of Meta's rates. For a low volume (e.g. 200 messages/month), it would cost you about **1–2 €/month**, with a very quick initial setup.
  - **Fixed-fee platforms (ManyContacts, Wati, 360dialog):** Cost between **39 € and 49 €/month**. They make sense for customer support teams, but are unnecessary for a CV chatbot.

#### 3. LLM Infrastructure and Usage

Apart from the WhatsApp channel, the technical costs of the architecture we have already discussed are added:

- **AI model (Gemini Flash / GPT-4o-mini):** For CV and scheduling conversations, token consumption for a hundred conversations per month usually comes to less than **1 € – 2 €/month**.
- **Server hosting (self-hosted n8n or FastAPI on Railway/VPS):** Between **0 € and 6 €/month** depending on the chosen platform.

#### Estimated Total Monthly Cost for Your Use Case

If you connect **Meta Cloud API directly with n8n or FastAPI** and have a moderate volume (fewer than 1,000 reply messages per month):

- **WhatsApp (Meta API):*- **0.00 €**
- **Dedicated phone number (eSIM/SIM):** ~0–5 €/month (depending on the line maintenance fee)
- **Server + AI model API:** ~1–6 €/month
- **Approximate total:*- **Between 1 € and 11 € per month**.

---

## Chosen Option

CrewAI
GitHub
Railway
Telegram
Google Drive
Google Calendar

---

## Changelog

### v0.3.1 — 2026-12-22

**Changed**
- Phone number and email removed from the sample CV in `data/cv.md` again. The CV content was updated in the same change.

### v0.3.0 — 2026-12-10

**Changed**
- The default AI model is now Claude Sonnet (`anthropic/claude-sonnet-5-5`) instead of `gpt-4o-mini`. Set `ANTHROPIC_API_KEY`; set `LLM_MODEL` to keep another model.
- `requirements.txt` installs CrewAI's Anthropic extra, which the Claude model needs.

**Fixed**
- The setup scripts must be run as modules from the project root: `python -m scripts.google_auth` and `python -m scripts.set_webhook`. The file-path form failed with `No module named 'app'`.

### v0.2.0 — 2026-12-10

**Added**
- The log shows whether the Telegram connection works. At startup it reports the bot name and the registered webhook, or the error if the token is wrong.
- The log shows each incoming message (chat ID and whether it is text) and each reply sent. Message text is not logged.
- `scripts/set_webhook.py` checks the connection, registers the webhook, reads it back, and reports any error.

**Fixed**
- The bot token no longer appears in the logs, through request URLs or error messages.

### v0.1.1 — 2026-12-10

**Changed**
- Contact details (phone number and email) removed from the sample CV in `data/cv.md`.

### v0.1.0 — 2026-12-10

**Added**:

- Telegram chatbot that answers questions about your experience using only your CV (`data/cv.md`).
- Sends your CV PDF from Google Drive on request.
- Books 30-minute work meetings in Google Calendar, with booking rules for working hours, notice period, booking window and one active booking per email address.
- Per-chat rate limit and message length limit, plus a reply length cap for the LLM.
- Docker image and Railway deployment setup, with a `/health` endpoint.
- `scripts/google_auth.py` to generate the Google OAuth token, and `scripts/set_webhook.py` to register the Telegram webhook.
- Setup guide in `SETUP.md`.
