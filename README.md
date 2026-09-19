# AWS Builder Challenge Automation Pipeline 🚀

An end-to-end automated detection, analysis, and notification pipeline that monitors the [AWS Builder Center](https://builder.aws.com) for new developer and weekend challenges. 

When a new challenge is detected, the pipeline automatically:
1. **Scrapes** full challenge details using Playwright headless Chromium.
2. **Extracts** structured metadata (deadlines, prizes, swag, technical requirements) using **Google Gemini AI**.
3. **Generates** an actionable step-by-step **AI Implementation Plan** (strategy, execution steps, standout tips, pitfalls).
4. **Highlights Swag Priority** (automatically flags **AWS Builder Jacket** rewards with `🧥 [JACKET ALERT]` for speed-based "First 50" submissions).
5. **Delivers** a responsive HTML alert email straight to your inbox via the **Gmail API**.
6. **Tracks** state and health automatically via GitHub Actions CI/CD to prevent duplicate emails and report scraper breakage.

---

## 🌟 Key Features

* **Headless SPA Scraping**: Uses Playwright to render and parse AWS Builder Center's dynamic React SPA.
* **Anti-Hallucination AI Grounding**: Injects current year context into Gemini prompts and enforces code-level regex validation to prevent past-year deadline hallucinations.
* **AWS Builder Jacket Detection**: Detects speed-critical jacket rewards in titles, swag, or prizes and flags emails with `🧥 [JACKET ALERT]` subject tags and prominent warning banners.
* **Persistent Change Detection**: Remembers previously processed challenges in `seen_challenges.json` to prevent spamming.
* **Scraper Health Monitoring**: Tracks consecutive zero-scrape runs in `health.json` and automatically sends a warning email if the site layout changes or blocks requests 2+ runs in a row.
* **Robust Gmail Auth & Pre-Flight Check**: Performs pre-flight token validation, raising `GmailAuthExpiredError` upfront to prevent burning API calls when credentials expire.
* **Stateless CI/CD Automation**: Scheduled GitHub Actions workflow runs every Friday & Saturday, auto-committing state files and uploading debug artifacts (`screenshots` & `failed_scrape HTML`).

---

## 🏗️ Architecture & Project Structure

```text
AWS-Automation/
├── .github/
│   └── workflows/
│       └── challenge-check.yml   # Scheduled & manual GitHub Actions pipeline
├── scraper.py                    # Playwright scraper for listing & detail pages
├── filters.py                    # Keyword filtering logic for actionable challenges
├── tracker.py                    # Persistent state (seen_challenges.json & health.json)
├── gemini_extract.py             # Gemini metadata extraction + date validation
├── gemini_plan.py                # Gemini implementation plan generator
├── gmail_sender.py               # Gmail API OAuth 2.0 sender & HTML template builder
├── main.py                       # Production orchestration entrypoint
├── seen_challenges.json          # Tracked challenge IDs (committed to git)
├── health.json                   # Consecutive zero-scrape health state (committed to git)
├── requirements.txt              # Python dependencies
└── README.md                     # Project documentation
```

---

## ⚙️ Configuration & Environment Variables

The pipeline requires three primary environment variables / GitHub Secrets:

| Secret / Env Var | Description |
| :--- | :--- |
| `GEMINI_API_KEY` | Google Gemini API Key for metadata extraction and planning. |
| `NOTIFICATION_EMAIL` | Recipient email address where challenge alerts are delivered. |
| `GMAIL_TOKEN_BASE64` | Base64-encoded `token.json` generated from OAuth 2.0 flow for Gmail API. |

---

## 🛠️ Local Setup Instructions

### 1. Prerequisites
- Python 3.12+
- Google Cloud Project with Gmail API enabled (Desktop OAuth 2.0 Client ID)
- Gemini API key from Google AI Studio

### 2. Installation
```bash
# Clone the repository
git clone https://github.com/dashmeet2023/AWS-Automation.git
cd AWS-Automation

# Install dependencies
pip install -r requirements.txt

# Install Playwright Chromium browser
playwright install chromium
```

### 3. Environment Setup
Create a `.env` file in the project root:
```env
GEMINI_API_KEY=your_gemini_api_key
NOTIFICATION_EMAIL=your_email@example.com
```

Place your `credentials.json` (downloaded from Google Cloud Console) in the project root to authenticate Gmail on first run:
```bash
python -c "from gmail_sender import authenticate_gmail; authenticate_gmail()"
```
*(This opens a browser window to grant Gmail send permissions and generates `token.json`).*

---

## 🚀 Usage & CLI Flags

### Normal Run (Full Production Flow)
```bash
python main.py
```
Scrapes listing -> filters new -> extracts metadata -> generates plan -> sends email -> records state.

### Testing Flags
```bash
# Preview new challenges without saving state
python main.py --dry-run

# Run pipeline without sending email alerts
python main.py --no-email

# Force re-processing of actionable challenges even if already seen
python main.py --force

# Override recipient email address
python main.py --email custom_recipient@example.com
```

---

## 🤖 GitHub Actions CI/CD Pipeline

The workflow (`.github/workflows/challenge-check.yml`) runs on a scheduled cron:
* **Fridays at 18:00 UTC** (1:00 PM EST — Weekend Challenge launch time)
* **Saturdays at 06:00 UTC** (Weekend updates check)
* **Manual Trigger**: Can be dispatched on-demand at any time via GitHub Actions UI (**Actions > AWS Builder Challenge Pipeline > Run workflow**).

---

## 🛡️ License

Private project developed for personal AWS Builder Challenge tracking and automation.
