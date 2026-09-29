# AWS Builder Center Autonomous Multi-Cloud & AI Branding Automation 🚀

[![AWS Builder Center Automation](https://img.shields.io/badge/AWS-Builder_Center_Automation-ff9900?style=for-the-badge&logo=amazonaws&logoColor=white)](https://builder.aws.com)
[![Google Gemini AI](https://img.shields.io/badge/AI-Google_Gemini_3.5_Flash-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://ai.google.dev)
[![Meta WhatsApp API](https://img.shields.io/badge/WhatsApp-Meta_Cloud_API-25D366?style=for-the-badge&logo=whatsapp&logoColor=white)](https://developers.facebook.com)
[![GitHub Actions](https://img.shields.io/badge/Cloud_CI/CD-GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/dashmeet2023/AWS-Automation/actions)

An end-to-end, 100% automated multi-cloud system for [AWS Builder Center](https://builder.aws.com) (`@dashmeetsingh1222`). The pipeline scrapes challenges/hackathons, detects physical swag rewards (`🧥 [JACKET ALERT]`), generates Gemini AI solution plans, auto-executes daily profile visit/like/wishlist streaks, dispatches daily digests to Gmail & Meta WhatsApp Cloud API, handles 2-way AI branding features (PDF-to-Article publishing, Bio-based article recommendations, Sunday AI Performance Coach), and runs 24/7 on GitHub Actions.

---

## 🍽️ System Overview & Core Capabilities

| Module | Core Functionality | Execution / Status |
| :--- | :--- | :--- |
| 🤖 **Challenge & Swag Engine** (`main.py`, `scraper.py`) | Scrapes `builder.aws.com` & `/build/hackathons`, extracts deadlines & prizes with Gemini AI, flags `🧥 [JACKET ALERT]` rewards, and generates implementation plans. | ✅ LIVE (GitHub Actions 24/7) |
| ⚡ **Autonomous Badge Completer** (`auto_badge_completer.py`) | Restores authenticated session (`builder_session.json`), executes daily visits for 30-Day & 90-Day Visit Streaks, auto-likes community feeds, and votes on wishlists. | ✅ LIVE (GitHub Actions 24/7) |
| 📊 **Daily Profile Progress Tracker** (`profile_tracker.py`) | Monitors profile badge progress (5 / 21 Badges Unlocked), tracks remaining 16 badges, and dispatches daily digests. | ✅ LIVE (GitHub Actions 24/7) |
| 💬 **Meta WhatsApp Cloud API** (`whatsapp_notifier.py`) | Sends text digests, template fallbacks, and native clickable interactive buttons directly to user's phone (`+918448646163`). | ✅ LIVE |
| 🧠 **Conversational AI Bot Brain** (`bot_brain.py`) | Dual-engine AI assistant powered by Gemini 3.5 Flash Lite. Reads live local system context (streaks, badges, settings, swag radar) to answer automator questions and general AWS/coding queries. | ✅ LIVE |
| 🔌 **Interactive WhatsApp Webhook Server** (`whatsapp_webhook_server.py`) | Flask Webhook server receiving WhatsApp events, handling button clicks (`[📄 Upload PDF]`, `[📧 Toggle Email]`, `[📊 Check Status]`), and auto-publishing incoming PDF attachments. | ✅ LIVE |
| 📝 **Option 1: PDF-to-Article Publisher** (`publish_article.py`) | Extracts text from uploaded PDF documents (`pypdf`), formats them with Gemini AI into Markdown tech articles, and publishes to AWS Builder Center via Playwright. | ✅ LIVE |
| 💡 **Option 2: Bio Interest Matcher** (`article_suggester.py`) | Matches user bio interests with active challenges and sends personalized article suggestions to WhatsApp. | ✅ LIVE |
| 🏋️ **Option 3: Sunday AI Performance Coach** (`weekly_coach.py`) | Evaluates weekly badge progress, visit streaks, likes, and wishlist votes, sending a dynamic celebratory/alert coach report on weekends. | ✅ LIVE (Weekend Cron) |
| 🔕 **Toggleable Settings Manager** (`settings_manager.py`) | Allows toggling Gmail email notifications (`user_settings.json`) without affecting daily visit/like/wishlist streaks, scrapers, or WhatsApp updates. | ✅ LIVE |

---

## 🏗️ Architecture & Directory Structure

```text
AWS-Automation/
├── .github/
│   └── workflows/
│       └── challenge-check.yml       # Scheduled 24/7 GitHub Actions workflow (2:30 PM IST / 09:00 UTC)
├── main.py                           # Challenge scraper, Gemini AI planner, swag detector & notifier
├── scraper.py                        # Playwright SPA scraper using domcontentloaded network resilience
├── auto_badge_completer.py           # Autonomous badge & streak completer (30-day/90-day visit, like, wishlist)
├── profile_tracker.py                # Daily profile badge digest & tracker (5/21 badges unlocked)
├── whatsapp_notifier.py              # Meta WhatsApp Cloud API dispatcher (text, template fallback, buttons)
├── whatsapp_webhook_server.py        # Flask Webhook server for real-time WhatsApp interactive button & PDF uploads
├── bot_brain.py                      # Gemini 3.5 Flash Lite Conversational Engine with live system context
├── publish_article.py                # Option 1: PDF-to-Article Auto Publisher (pypdf + Gemini + Playwright)
├── article_suggester.py              # Option 2: Bio interest matcher & daily challenge article suggester
├── weekly_coach.py                   # Option 3: Sunday AI Performance Coach evaluating weekly metrics
├── settings_manager.py               # User preference settings manager (email notification toggles)
├── user_settings.json                # User preferences storage file (email notification state)
├── weekly_stats.json                 # Weekly metric & streak tracker storage file
├── builder_session.json              # Playwright authenticated session state storage file
├── requirements.txt                  # Python dependencies
└── README.md                         # Detailed system documentation
```

---

## ⚙️ Required Credentials & Environment Variables

Place these in your `.env` file for local runs or in **GitHub Repository Secrets** for cloud automation:

| Secret / Environment Variable | Description |
| :--- | :--- |
| `GEMINI_API_KEY` | Google Gemini API Key from Google AI Studio. |
| `NOTIFICATION_EMAIL` | Recipient email address for Gmail digests (`dashmeetsinghdelhi@gmail.com`). |
| `GMAIL_TOKEN_BASE64` | Base64-encoded `token.json` for Gmail OAuth 2.0 dispatch. |
| `BUILDER_SESSION_BASE64` | Base64-encoded `builder_session.json` for Playwright state restoration. |
| `WHATSAPP_TOKEN` | Meta WhatsApp Cloud API Permanent/User Access Token. |
| `WHATSAPP_PHONE_NUMBER_ID` | Meta WhatsApp Cloud API Phone Number ID (`1401246306399560`). |
| `WHATSAPP_RECIPIENT_NUMBER` | Recipient WhatsApp phone number (`918448646163`). |
| `WHATSAPP_VERIFY_TOKEN` | Secret token for Meta Webhook verification (`aws_builder_webhook_secret_2026`). |

---

## 🛠️ Local Setup Instructions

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
NOTIFICATION_EMAIL=dashmeetsinghdelhi@gmail.com
WHATSAPP_TOKEN=your_meta_whatsapp_token
WHATSAPP_PHONE_NUMBER_ID=1401246306399560
WHATSAPP_RECIPIENT_NUMBER=918448646163
WHATSAPP_VERIFY_TOKEN=aws_builder_webhook_secret_2026
```

---

## 🚀 Usage & Script Commands

### 1. Main Pipeline Execution (Scraper + Streaks + AI Planner)
```powershell
python main.py
```

### 2. Autonomous Badge & Streak Completer
```powershell
python auto_badge_completer.py
```

### 3. Daily Profile Tracker
```powershell
python profile_tracker.py
```

### 4. Option 1: PDF-to-Article Auto Publisher
```powershell
python publish_article.py "path\to\your_document.pdf"
```

### 5. Option 2: Bio Interest Article Suggester
```powershell
python article_suggester.py
```

### 6. Option 3: Sunday AI Performance Coach
```powershell
python weekly_coach.py
```

### 7. Interactive WhatsApp Webhook Server
```powershell
python whatsapp_webhook_server.py
```

---

## 📱 Meta WhatsApp Interactive Bot & Webhook Setup

To connect Meta WhatsApp Cloud API to your interactive webhook server for real-time button clicks and PDF uploads:

1. Start local webhook server:
   ```powershell
   python whatsapp_webhook_server.py
   ```
2. Start ngrok tunnel:
   ```powershell
   ngrok http 5000
   ```
3. Open **Meta Developer Console** -> **WhatsApp** -> **Configuration** -> **Webhook**:
   - **Callback URL:** `https://your-ngrok-url.ngrok-free.app/webhook`
   - **Verify Token:** `aws_builder_webhook_secret_2026`
4. Save and subscribe to `messages`.

---

## 🤖 24/7 Cloud Automation (GitHub Actions)

The workflow (`.github/workflows/challenge-check.yml`) runs automatically:
- **Daily Cron:** Runs every day at **2:30 PM IST** (09:00 UTC).
- **Weekend Cron:** Extra checks on Friday & Saturday for weekend challenge drops.
- **Manual Trigger:** Can be manually executed at any time from GitHub Actions UI (**Actions > AWS Builder Challenge Pipeline > Run workflow**).

---

## 🛡️ License

Private repository developed for automated AWS Builder Center challenge scraping, profile streak maintenance, and AI-driven content generation.
