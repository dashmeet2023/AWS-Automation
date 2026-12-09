# AWS Builder Center Automation Pipeline

[![AWS Builder Center Automation](https://img.shields.io/badge/AWS-Builder_Center_Automation-ff9900?style=for-the-badge&logo=amazonaws&logoColor=white)](https://builder.aws.com)
[![Google Gemini AI](https://img.shields.io/badge/AI-Google_Gemini-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://ai.google.dev)
[![Meta WhatsApp API](https://img.shields.io/badge/WhatsApp-Meta_Cloud_API-25D366?style=for-the-badge&logo=whatsapp&logoColor=white)](https://developers.facebook.com)
[![GitHub Actions](https://img.shields.io/badge/Cloud_CI/CD-GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/dashmeet2023/AWS-Automation/actions)

An automated pipeline for [AWS Builder Center](https://builder.aws.com) that scrapes challenges and hackathons, generates Google Gemini implementation plans, tracks profile badge progress, and dispatches digests via Gmail and Meta WhatsApp Cloud API. It also provides local scripts for PDF-to-article publishing, bio-based article suggestions, a weekly summary coach, and an optional self-hosted WhatsApp webhook server. The scheduled pipeline runs on GitHub Actions on 3 cron schedules (daily at **09:00 UTC**, Friday at **18:00 UTC**, and Saturday at **06:00 UTC**) plus manual trigger (`workflow_dispatch`).

---

## System Overview & Core Capabilities

| Module | Core Functionality | Execution / Status |
| :--- | :--- | :--- |
| 🤖 **Challenge & Planning Engine** (`main.py`, `scraper.py`) | Scrapes `builder.aws.com` and `/build/hackathons`, extracts deadlines and prizes with Gemini AI, and generates implementation plans. | Scheduled (GitHub Actions) |
| 📊 **Daily Profile Progress Tracker** (`profile_tracker.py`) | Monitors profile badge progress on AWS Builder Center and dispatches daily digests. | Scheduled (GitHub Actions) |
| 💬 **Meta WhatsApp Cloud API** (`whatsapp_notifier.py`) | Sends text digests, template fallbacks, and interactive button messages to the configured recipient phone (`+<your_whatsapp_number>`). | Scheduled (GitHub Actions) |
| 🧠 **Conversational AI Bot Brain** (`bot_brain.py`) | Gemini-powered assistant that reads local system context (streaks, badges, settings) to answer user queries via the webhook. | Optional (self-hosted webhook) |
| 🔌 **Interactive WhatsApp Webhook Server** (`whatsapp_webhook_server.py`) | Flask webhook server receiving WhatsApp events, handling button clicks (`[📄 Upload PDF]`, `[📧 Toggle Email]`, `[📊 Check Status]`), and triggering PDF-to-article publishing. Not deployed by the workflow. | Optional (self-hosted webhook) |
| 📝 **Option 1: PDF-to-Article Publisher** (`publish_article.py`) | Extracts text from PDF documents (`pypdf`), formats them with Gemini AI into Markdown tech articles, and publishes to AWS Builder Center via Playwright. | Run locally |
| 💡 **Option 2: Bio Interest Matcher** (`article_suggester.py`) | Matches user bio interests with active challenges and sends personalized article suggestions to WhatsApp. | Run locally |
| 🏋️ **Option 3: Sunday AI Performance Coach** (`weekly_coach.py`) | Evaluates weekly badge progress and activity metrics, sending a summary report to WhatsApp. | Run locally |
| 🔕 **Toggleable Settings Manager** (`settings_manager.py`) | Allows toggling Gmail email notifications (`user_settings.json`) without affecting scrapers or WhatsApp updates. | Optional (self-hosted webhook) |

---

## Architecture & Directory Structure

```text
AWS-Automation/
├── .github/
│   └── workflows/
│       └── challenge-check.yml       # Scheduled GitHub Actions workflow + push/PR pytest job
├── tests/
│   └── test_whatsapp_webhook.py      # Unit tests for webhook verification, auth, and sanitization
├── main.py                           # Challenge scraper, Gemini AI planner, and notifier
├── scraper.py                        # Playwright SPA scraper using domcontentloaded network resilience
├── auto_badge_completer.py           # Session-based daily activity script
├── profile_tracker.py                # Daily profile badge digest & tracker
├── whatsapp_notifier.py              # Meta WhatsApp Cloud API dispatcher (text, template fallback, buttons)
├── whatsapp_webhook_server.py        # Optional self-hosted Flask webhook server for WhatsApp events & PDF uploads
├── bot_brain.py                      # Gemini conversational engine with local system context
├── publish_article.py                # Option 1: PDF-to-Article Auto Publisher (pypdf + Gemini + Playwright)
├── article_suggester.py              # Option 2: Bio interest matcher & daily challenge article suggester
├── weekly_coach.py                   # Option 3: Weekly performance summary script
├── settings_manager.py               # User preference settings manager (email notification toggles)
├── user_settings.json                # User preferences storage file (email notification state)
├── weekly_stats.json                 # Weekly metric & streak tracker storage file
├── pytest.ini                        # Pytest configuration scoping discovery to tests/
├── requirements.txt                  # Python dependencies
└── README.md                         # System documentation
```

---

## Required Credentials & Environment Variables

Place these in your `.env` file for local runs or in **GitHub Repository Secrets** for scheduled runs:

| Secret / Environment Variable | Description |
| :--- | :--- |
| `GEMINI_API_KEY` | Google Gemini API Key from Google AI Studio (`your_gemini_api_key`). |
| `NOTIFICATION_EMAIL` | Recipient email address for Gmail digests (`your_email@example.com`). |
| `GMAIL_TOKEN_BASE64` | Base64-encoded `token.json` for Gmail OAuth 2.0 dispatch (`your_base64_gmail_token`). |
| `BUILDER_SESSION_BASE64` | Base64-encoded `builder_session.json` for Playwright state restoration (`your_base64_builder_session`). |
| `WHATSAPP_TOKEN` | Meta WhatsApp Cloud API Permanent/User Access Token (`your_meta_whatsapp_token`). |
| `WHATSAPP_PHONE_NUMBER_ID` | Meta WhatsApp Cloud API Phone Number ID (`your_whatsapp_phone_number_id`). |
| `WHATSAPP_RECIPIENT_NUMBER` | Recipient WhatsApp phone number (`your_whatsapp_recipient_number`). |
| `WHATSAPP_VERIFY_TOKEN` | Secret token for Meta Webhook verification (`your_whatsapp_verify_token`). |
| `WHATSAPP_APP_SECRET` | Meta App Secret used to verify `X-Hub-Signature-256` HMAC-SHA256 signatures on incoming webhook POST requests (`your_meta_app_secret`). |

---

## Local Setup Instructions

### 1. Prerequisites
- **Python 3.12+**
- **Playwright Chromium Browser**
- **Meta WhatsApp Cloud API Account**
- **Google Gemini API Key**

### 2. Installation
```powershell
# Clone the repository
git clone https://github.com/dashmeet2023/AWS-Automation.git
cd "AWS-Automation"

# Install Python dependencies
pip install -r requirements.txt

# Install Playwright Chromium browser binary
playwright install chromium
```

### 3. Environment File Configuration
Create a `.env` file in the project directory:
```env
GEMINI_API_KEY=your_gemini_api_key
NOTIFICATION_EMAIL=your_email@example.com
WHATSAPP_TOKEN=your_meta_whatsapp_token
WHATSAPP_PHONE_NUMBER_ID=your_whatsapp_phone_number_id
WHATSAPP_RECIPIENT_NUMBER=your_whatsapp_recipient_number
WHATSAPP_VERIFY_TOKEN=your_whatsapp_verify_token
WHATSAPP_APP_SECRET=your_meta_app_secret
```

---

## Usage & Script Commands

### 1. Main Pipeline Execution (Scraper + AI Planner + Notifier)
```powershell
python main.py
```

### 2. Daily Profile Tracker
```powershell
python profile_tracker.py
```

### 3. Option 1: PDF-to-Article Auto Publisher
```powershell
python publish_article.py "path\to\your_document.pdf"
```

### 4. Option 2: Bio Interest Article Suggester
```powershell
python article_suggester.py
```

### 5. Option 3: Weekly Performance Summary
```powershell
python weekly_coach.py
```

### 6. Optional Self-Hosted WhatsApp Webhook Server
```powershell
python whatsapp_webhook_server.py
```

---

## Meta WhatsApp Interactive Bot & Webhook Setup (Optional / Self-Hosted)

The webhook server is **not** deployed by GitHub Actions. To run it yourself for real-time button clicks and PDF uploads:

1. Start the local webhook server:
   ```powershell
   python whatsapp_webhook_server.py
   ```
2. Expose it over HTTPS (for example, via ngrok):
   ```powershell
   ngrok http 5000
   ```
3. Open **Meta Developer Console** -> **WhatsApp** -> **Configuration** -> **Webhook**:
   - **Callback URL:** `https://your-ngrok-url.ngrok-free.app/webhook`
   - **Verify Token:** `your_whatsapp_verify_token`
4. Save and subscribe to `messages`.

---

## GitHub Actions Automation

The workflow (`.github/workflows/challenge-check.yml`) runs on:
- **3 Cron Schedules:**
  - Daily at **09:00 UTC**
  - Fridays at **18:00 UTC**
  - Saturdays at **06:00 UTC**
- **Manual Trigger:** Can be executed on demand from GitHub Actions UI (**Actions > AWS Builder Challenge Pipeline > Run workflow**).
- **CI Tests:** A separate `tests` job runs `pytest -q` on `push` and `pull_request` events.

---

## Security

- **Secret Management:** Credentials and tokens are stored in **GitHub Repository Secrets** for CI/scheduled runs or in a local `.env` file (excluded via `.gitignore`), never hardcoded in source files.
- **Webhook Signature Verification:** `POST /webhook` verifies Meta's `X-Hub-Signature-256` header against the raw request body using HMAC-SHA256 with `WHATSAPP_APP_SECRET` (`hmac.compare_digest`), returning `403` on missing or mismatched signatures.
- **Sender Allowlist:** Incoming webhook messages are processed only when the normalized sender matches `WHATSAPP_RECIPIENT_NUMBER`.
- **Filename Sanitization:** Uploaded document filenames are stripped with `os.path.basename`, restricted to `[A-Za-z0-9._-]`, required to end with `.pdf`, and checked to remain inside `uploads/`.
- **Startup Token Enforcement:** `WHATSAPP_VERIFY_TOKEN` is required at server startup (raising `RuntimeError` if unset) and is never logged or printed.

---

## Testing

Run the unit test suite locally with:

```powershell
pytest -q
```

All tests in `tests/test_whatsapp_webhook.py` stub `whatsapp_notifier`, `settings_manager`, `publish_article`, and `bot_brain` so they run offline without API keys or external network requests. The `tests` job in `.github/workflows/challenge-check.yml` executes `pytest -q` automatically on `push` and `pull_request`.

---

## License

Private repository developed for automated AWS Builder Center challenge scraping, profile tracking, and AI-assisted content workflows.
