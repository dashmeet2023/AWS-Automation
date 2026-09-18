# AWS Builder Challenge Automation — Setup & Deployment Guide

This guide walks you through configuring credentials, setting up GitHub Secrets, and deploying the automated pipeline via GitHub Actions.

---

## 1. Local Environment Setup

Create a `.env` file in the root directory (`d:\AWS Automation\.env`) with:

```dotenv
GEMINI_API_KEY=your_gemini_api_key_from_google_ai_studio
NOTIFICATION_EMAIL=your_email@gmail.com
```

> **Security Note**: The `.env`, `credentials.json`, and `token.json` files are all included in `.gitignore` and must **never** be committed to Git.

---

## 2. GitHub Secrets Configuration

To run the pipeline in GitHub Actions, configure **3 Repository Secrets** in your GitHub repository:

**Path**: Go to your repository on GitHub &rarr; **Settings** &rarr; **Secrets and variables** &rarr; **Actions** &rarr; Click **New repository secret**.

| Secret Name | Value |
|-------------|-------|
| `GEMINI_API_KEY` | Your Gemini API key from Google AI Studio. |
| `NOTIFICATION_EMAIL` | The recipient email address where challenge alert emails should be sent. |
| `GMAIL_TOKEN_BASE64` | The base64-encoded string of your local `token.json`. |

### How to Generate `GMAIL_TOKEN_BASE64`:

Run this command in PowerShell from the project directory. It copies the base64 string directly to your clipboard:

```powershell
[Convert]::ToBase64String([System.IO.File]::ReadAllBytes("token.json")) | Set-Clipboard
```

Then in GitHub, create the secret `GMAIL_TOKEN_BASE64` and press `Ctrl+V` to paste.

---

## 3. If you see 'GmailAuthExpiredError' in the Actions logs

If a token is revoked, expired beyond its refresh window, or permissions change, the pipeline fails fast at startup with:

```text
CRITICAL ERROR: Gmail authentication failed pre-flight check!
Gmail OAuth token has expired or was revoked and cannot be refreshed.
The GMAIL_TOKEN_BASE64 secret must be regenerated manually — see SETUP.md for instructions.
```

When this happens, follow these **3 quick steps** to restore automation:

### Step 1: Regenerate `token.json` locally
Open PowerShell in `d:\AWS Automation` and run:

```powershell
python -c "from gmail_sender import authenticate_gmail; authenticate_gmail()"
```
This starts the local OAuth listener and opens your default browser. Sign in and click **Allow**. A fresh `token.json` will be saved.

### Step 2: Copy the new base64 token to your clipboard
Run in PowerShell:

```powershell
[Convert]::ToBase64String([System.IO.File]::ReadAllBytes("token.json")) | Set-Clipboard
```

### Step 3: Update the GitHub Secret
1. Go to your GitHub repository &rarr; **Settings** &rarr; **Secrets and variables** &rarr; **Actions**.
2. Click on **`GMAIL_TOKEN_BASE64`** &rarr; click **Update**.
3. Paste the new base64 string from your clipboard &rarr; click **Update secret**.

The next scheduled run (or manual `workflow_dispatch`) will immediately succeed.

---

## 4. Running the Pipeline Manually

- **Full unattended production run**:
  ```powershell
  python main.py
  ```
- **Preview mode (does not send email or update seen state)**:
  ```powershell
  python main.py --dry-run --no-email
  ```
- **Force re-analyze and email existing challenges**:
  ```powershell
  python main.py --force
  ```
