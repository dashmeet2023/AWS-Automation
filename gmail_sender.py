"""
Gmail API Notification Sender (Part 5 of 7)
============================================
Handles OAuth 2.0 authentication and sends cleanly formatted HTML emails
containing challenge details and generated implementation plans via Gmail API.
"""

import base64
import html
import logging
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger("aws_scraper")

# ---------------------------------------------------------------------------
# Configuration & Scopes
# ---------------------------------------------------------------------------
# Only requesting permission to send emails
SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

CREDENTIALS_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "credentials.json"
)
TOKEN_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "token.json"
)


class GmailAuthExpiredError(Exception):
    """
    Raised when Gmail OAuth token has expired or is invalid, cannot be refreshed,
    and no interactive credentials.json exists to re-authenticate (e.g. in headless CI/CD).
    """
    pass


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
def authenticate_gmail(
    credentials_path: str = CREDENTIALS_FILE,
    token_path: str = TOKEN_FILE,
) -> Any:
    """
    Authenticate with Gmail API using OAuth 2.0.

    On subsequent runs, uses the cached token and refreshes it automatically.
    If the refresh fails and no credentials.json exists (such as in headless CI),
    raises a loud GmailAuthExpiredError immediately.

    Args:
        credentials_path: Path to credentials.json downloaded from Google Cloud.
        token_path: Path where token.json will be stored/cached.

    Returns:
        Gmail API service resource.

    Raises:
        GmailAuthExpiredError: When token cannot be refreshed and cannot be recovered.
    """
    creds = None

    if os.path.exists(token_path):
        try:
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)
        except Exception as e:
            logger.warning("Could not parse existing token.json (%s).", e)
            creds = None

    # If no valid credentials available or token expired, attempt refresh
    if creds and not creds.valid:
        if creds.expired and creds.refresh_token:
            logger.info("Attempting to refresh expired Gmail OAuth token...")
            try:
                creds.refresh(Request())
                logger.info("Gmail OAuth token refreshed successfully.")
                # Save refreshed token back to disk
                with open(token_path, "w", encoding="utf-8") as token_file:
                    token_file.write(creds.to_json())
            except Exception as e:
                logger.error("Token refresh failed: %s", e)
                creds = None
        else:
            logger.warning("Existing token is invalid and has no refresh token.")
            creds = None

    # If creds are still not valid
    if not creds or not creds.valid:
        # In CI/CD or production runners without credentials.json, fail loudly
        if not os.path.exists(credentials_path):
            raise GmailAuthExpiredError(
                "Gmail OAuth token has expired or was revoked and cannot be refreshed. "
                "The GMAIL_TOKEN_BASE64 secret must be regenerated manually — see SETUP.md for instructions."
            )

        logger.info("Starting local server OAuth flow for Gmail...")
        flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
        creds = flow.run_local_server(port=0)

        # Save credentials for future runs
        with open(token_path, "w", encoding="utf-8") as token_file:
            token_file.write(creds.to_json())
        logger.info("Cached OAuth token saved to: %s", token_path)

    return build("gmail", "v1", credentials=creds)


# ---------------------------------------------------------------------------
# Jacket Reward Detection & HTML Template Builder
# ---------------------------------------------------------------------------
def is_jacket_challenge(challenge_json: dict[str, Any]) -> bool:
    """
    Check if the challenge offers or references the AWS Builder Jacket.
    Inspects swag, prize, title, and summary for 'jacket' (case-insensitive).
    """
    fields_to_check = [
        str(challenge_json.get("swag") or ""),
        str(challenge_json.get("prize") or ""),
        str(challenge_json.get("challenge_title") or ""),
        str(challenge_json.get("brief_summary") or ""),
    ]
    return any("jacket" in text.lower() for text in fields_to_check)


def build_challenge_email_html(
    challenge_json: dict[str, Any],
    plan_json: dict[str, Any],
    challenge_url: Optional[str] = None,
) -> str:
    """
    Construct a responsive, clean HTML email combining challenge metadata
    and implementation plan.

    Args:
        challenge_json: Output dictionary from gemini_extract.py.
        plan_json: Output dictionary from gemini_plan.py.
        challenge_url: Direct URL to the challenge on AWS Builder Center.

    Returns:
        Full HTML string with inline CSS styles suitable for Gmail mobile/desktop.
    """
    title = html.escape(challenge_json.get("challenge_title") or "AWS Builder Challenge")
    summary = html.escape(challenge_json.get("brief_summary") or "")
    deadline = challenge_json.get("deadline")
    prize = challenge_json.get("prize")
    swag = challenge_json.get("swag")
    difficulty = challenge_json.get("difficulty_estimate") or "Intermediate"
    tech_reqs = challenge_json.get("technical_requirements") or []
    judging_criteria = challenge_json.get("judging_criteria") or []

    approach = html.escape(plan_json.get("approach_summary") or "")
    time_estimate = html.escape(plan_json.get("time_estimate") or "")
    steps = plan_json.get("step_by_step_plan") or []
    standout_tips = plan_json.get("standout_tips") or []
    pitfalls = plan_json.get("common_pitfalls") or []

    url = challenge_url or "#"

    # Jacket priority banner
    jacket_banner_html = ""
    if is_jacket_challenge(challenge_json):
        jacket_banner_html = """
                            <!-- Jacket High Priority Alert Banner -->
                            <div style="background-color:#fff8e1; border:1px solid #ffe082; border-left:5px solid #ff9900; border-radius:6px; padding:14px 18px; margin-bottom:24px;">
                                <div style="color:#b25e00; font-size:14px; font-weight:bold; text-transform:uppercase; letter-spacing:0.5px; margin-bottom:4px;">
                                    &#129509; PRIZE ALERT: AWS BUILDER JACKET DETECTED!
                                </div>
                                <p style="margin:0; color:#5d4037; font-size:14px; line-height:1.5;">
                                    This challenge offers the <strong>AWS Builder Jacket</strong>! These awards are typically speed-based (awarded to the <strong>first 50 qualifying submissions</strong>). Prioritize building, deploying, and publishing your article early to claim your jacket.
                                </p>
                            </div>
        """

    # Key details rows (only show prize/swag if not null)
    detail_rows = []
    if deadline:
        detail_rows.append(f"<tr><td style='padding:6px 0; color:#666; width:130px; font-weight:bold;'>Deadline:</td><td style='padding:6px 0; color:#111;'>{html.escape(deadline)}</td></tr>")
    if prize:
        detail_rows.append(f"<tr><td style='padding:6px 0; color:#666; font-weight:bold;'>Prize:</td><td style='padding:6px 0; color:#0e7025; font-weight:bold;'>{html.escape(prize)}</td></tr>")
    if swag:
        detail_rows.append(f"<tr><td style='padding:6px 0; color:#666; font-weight:bold;'>Swag:</td><td style='padding:6px 0; color:#854906; font-weight:bold;'>{html.escape(swag)}</td></tr>")
    if difficulty:
        detail_rows.append(f"<tr><td style='padding:6px 0; color:#666; font-weight:bold;'>Difficulty:</td><td style='padding:6px 0; color:#222; text-transform:capitalize;'>{html.escape(difficulty)}</td></tr>")

    details_table_html = "".join(detail_rows)

    # Technical requirements list
    tech_reqs_html = "".join(
        f"<li style='margin-bottom:6px;'>{html.escape(req)}</li>" for req in tech_reqs
    )

    # Judging criteria list (only if present)
    judging_section = ""
    if judging_criteria:
        judging_items = "".join(
            f"<li style='margin-bottom:6px;'>{html.escape(item)}</li>" for item in judging_criteria
        )
        judging_section = f"""
        <div style="margin-top:20px;">
            <h3 style="color:#232f3e; font-size:16px; margin:0 0 8px 0; border-bottom:1px solid #eee; padding-bottom:4px;">Judging Criteria</h3>
            <ul style="margin:0 0 16px 20px; padding:0; color:#333; font-size:14px; line-height:1.5;">
                {judging_items}
            </ul>
        </div>
        """

    # Steps list
    steps_html = "".join(
        f"<li style='margin-bottom:10px; line-height:1.5;'>{html.escape(step)}</li>" for step in steps
    )

    # Standout tips list
    tips_html = "".join(
        f"<li style='margin-bottom:8px; line-height:1.5;'>{html.escape(tip)}</li>" for tip in standout_tips
    )

    # Pitfalls list
    pitfalls_html = "".join(
        f"<li style='margin-bottom:8px; line-height:1.5; color:#9c1c1c;'>{html.escape(p)}</li>" for p in pitfalls
    )

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
</head>
<body style="margin:0; padding:0; background-color:#f4f6f8; font-family:-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; -webkit-font-smoothing:antialiased;">
    <table border="0" cellpadding="0" cellspacing="0" width="100%" style="table-layout:fixed; background-color:#f4f6f8;">
        <tr>
            <td align="center" style="padding:24px 12px;">
                <table border="0" cellpadding="0" cellspacing="0" width="100%" style="max-width:640px; background-color:#ffffff; border-radius:8px; overflow:hidden; box-shadow:0 2px 8px rgba(0,0,0,0.06); border:1px solid #e1e4e8;">
                    
                    <!-- Header Banner -->
                    <tr>
                        <td style="background-color:#232f3e; padding:24px 28px; text-align:left;">
                            <span style="display:inline-block; font-size:12px; font-weight:bold; color:#ff9900; text-transform:uppercase; letter-spacing:1px; margin-bottom:8px;">AWS Builder Challenge Alert</span>
                            <h1 style="color:#ffffff; font-size:22px; margin:0 0 12px 0; font-weight:600; line-height:1.3;">{title}</h1>
                            <a href="{html.escape(url)}" style="display:inline-block; background-color:#ff9900; color:#111111; text-decoration:none; padding:8px 16px; border-radius:4px; font-weight:bold; font-size:13px;">View on AWS Builder Center &rarr;</a>
                        </td>
                    </tr>

                    <!-- Main Body -->
                    <tr>
                        <td style="padding:28px;">
                            {jacket_banner_html}
                            <!-- Summary -->
                            <div style="margin-bottom:24px;">
                                <h2 style="color:#232f3e; font-size:17px; margin:0 0 8px 0;">Overview</h2>
                                <p style="margin:0; color:#333333; font-size:15px; line-height:1.6;">{summary}</p>
                            </div>

                            <!-- Key Details Table -->
                            <div style="background-color:#f8f9fa; border-radius:6px; padding:16px 20px; margin-bottom:24px; border:1px solid #edf0f2;">
                                <table border="0" cellpadding="0" cellspacing="0" width="100%" style="font-size:14px;">
                                    {details_table_html}
                                </table>
                            </div>

                            <!-- Technical Requirements -->
                            <div style="margin-bottom:24px;">
                                <h3 style="color:#232f3e; font-size:16px; margin:0 0 8px 0; border-bottom:1px solid #eee; padding-bottom:4px;">Technical Requirements</h3>
                                <ul style="margin:0 0 0 20px; padding:0; color:#333; font-size:14px;">
                                    {tech_reqs_html}
                                </ul>
                            </div>

                            {judging_section}

                            <!-- Implementation Plan Section -->
                            <div style="background-color:#ffffff; border:1px solid #d0d7de; border-radius:6px; padding:20px; margin-top:28px;">
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; border-bottom:2px solid #232f3e; padding-bottom:8px;">
                                    <h2 style="color:#232f3e; font-size:18px; margin:0;">AI Implementation Plan</h2>
                                    {f'<span style="background-color:#e1f0fa; color:#0550ae; font-size:12px; font-weight:bold; padding:4px 8px; border-radius:12px;">Est: {time_estimate}</span>' if time_estimate else ''}
                                </div>

                                <p style="color:#444; font-size:14px; line-height:1.6; margin:0 0 16px 0;"><strong>Strategy:</strong> {approach}</p>

                                <h4 style="color:#232f3e; font-size:14px; margin:16px 0 8px 0; text-transform:uppercase; letter-spacing:0.5px;">Step-by-Step Execution:</h4>
                                <ol style="margin:0 0 20px 20px; padding:0; color:#333; font-size:14px;">
                                    {steps_html}
                                </ol>

                                <h4 style="color:#0969da; font-size:14px; margin:16px 0 8px 0; text-transform:uppercase; letter-spacing:0.5px;">Standout Tips (Beyond the Basics):</h4>
                                <ul style="margin:0 0 20px 20px; padding:0; color:#333; font-size:14px;">
                                    {tips_html}
                                </ul>

                                <h4 style="color:#cf222e; font-size:14px; margin:16px 0 8px 0; text-transform:uppercase; letter-spacing:0.5px;">Common Pitfalls to Avoid:</h4>
                                <ul style="margin:0 0 0 20px; padding:0; font-size:14px;">
                                    {pitfalls_html}
                                </ul>
                            </div>

                        </td>
                    </tr>

                    <!-- Footer -->
                    <tr>
                        <td style="background-color:#fafbfc; padding:16px 28px; border-top:1px solid #eaecef; text-align:center; color:#6a737d; font-size:12px;">
                            Generated by AWS Builder Challenge Automation Pipeline &bull; Delivered via Gmail API
                        </td>
                    </tr>

                </table>
            </td>
        </tr>
    </table>
</body>
</html>
"""
    return html_content


def build_challenge_email_text(
    challenge_json: dict[str, Any],
    plan_json: dict[str, Any],
    challenge_url: Optional[str] = None,
) -> str:
    """Construct plain-text fallback version of the email."""
    title = challenge_json.get("challenge_title") or "AWS Builder Challenge"
    summary = challenge_json.get("brief_summary") or ""
    deadline = challenge_json.get("deadline")
    prize = challenge_json.get("prize")
    swag = challenge_json.get("swag")
    url = challenge_url or ""

    lines = []
    if is_jacket_challenge(challenge_json):
        lines.extend([
            "*" * 65,
            "[!] PRIZE ALERT: AWS BUILDER JACKET DETECTED!",
            "Speed is critical: Typically limited to first 50 qualifying entries!",
            "*" * 65,
            "",
        ])

    lines.extend([
        f"NEW AWS BUILDER CHALLENGE: {title}",
        f"Link: {url}",
        "=" * 60,
        "",
        "OVERVIEW:",
        summary,
        "",
    ])

    if deadline:
        lines.append(f"Deadline: {deadline}")
    if prize:
        lines.append(f"Prize: {prize}")
    if swag:
        lines.append(f"Swag: {swag}")
    lines.append("")

    lines.append("TECHNICAL REQUIREMENTS:")
    for req in challenge_json.get("technical_requirements", []):
        lines.append(f"- {req}")
    lines.append("")

    if challenge_json.get("judging_criteria"):
        lines.append("JUDGING CRITERIA:")
        for j in challenge_json.get("judging_criteria", []):
            lines.append(f"- {j}")
        lines.append("")

    lines.append("=" * 60)
    lines.append("IMPLEMENTATION PLAN")
    lines.append("=" * 60)
    lines.append(f"Estimated Time: {plan_json.get('time_estimate', 'N/A')}")
    lines.append(f"Approach: {plan_json.get('approach_summary', '')}")
    lines.append("")
    lines.append("STEPS:")
    for i, step in enumerate(plan_json.get("step_by_step_plan", []), 1):
        lines.append(f"{i}. {step}")
    lines.append("")
    lines.append("STANDOUT TIPS:")
    for tip in plan_json.get("standout_tips", []):
        lines.append(f"- {tip}")
    lines.append("")
    lines.append("COMMON PITFALLS:")
    for p in plan_json.get("common_pitfalls", []):
        lines.append(f"- {p}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Email Sender
# ---------------------------------------------------------------------------
def send_challenge_email(
    challenge_json: dict[str, Any],
    plan_json: dict[str, Any],
    to_email: str,
    challenge_url: Optional[str] = None,
    service: Optional[Any] = None,
) -> dict[str, Any]:
    """
    Format and send an alert email with challenge metadata and implementation
    plan via the Gmail API.

    Args:
        challenge_json: Structured challenge JSON from Part 3.
        plan_json: Implementation plan JSON from Part 4.
        to_email: Recipient email address.
        challenge_url: Direct URL to challenge page.
        service: Optional authenticated Gmail API resource.

    Returns:
        Gmail API response dictionary containing 'id' and 'threadId'.
    """
    if not service:
        service = authenticate_gmail()

    challenge_title = challenge_json.get("challenge_title") or "AWS Builder Challenge"
    if challenge_title.strip().lower().startswith("weekend challenge"):
        base_subject = f"AWS Alert: {challenge_title}"
    else:
        base_subject = f"New AWS Weekend Challenge: {challenge_title}"

    if is_jacket_challenge(challenge_json):
        subject = f"🧥 [JACKET ALERT] {base_subject}"
    else:
        subject = base_subject

    # Build MIME message with text and HTML alternatives
    message = MIMEMultipart("alternative")
    message["to"] = to_email
    message["subject"] = subject

    plain_text = build_challenge_email_text(challenge_json, plan_json, challenge_url)
    html_body = build_challenge_email_html(challenge_json, plan_json, challenge_url)

    message.attach(MIMEText(plain_text, "plain", "utf-8"))
    message.attach(MIMEText(html_body, "html", "utf-8"))

    # Encode raw message as base64url string
    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

    try:
        logger.info("Sending email to %s via Gmail API...", to_email)
        sent_message = (
            service.users()
            .messages()
            .send(userId="me", body={"raw": raw_message})
            .execute()
        )
        logger.info("Email sent successfully! Message ID: %s", sent_message.get("id"))
        return sent_message
    except HttpError as error:
        logger.error("Failed to send email via Gmail API: %s", error)
        raise


def send_simple_email(
    to_email: str,
    subject: str,
    body_text: str,
    service: Optional[Any] = None,
) -> dict[str, Any]:
    """
    Send a simple plain-text notification email via the Gmail API.

    Args:
        to_email: Recipient email address.
        subject: Email subject line.
        body_text: Plain-text body content.
        service: Optional authenticated Gmail API resource.

    Returns:
        Gmail API response dictionary.
    """
    if not service:
        service = authenticate_gmail()

    message = MIMEText(body_text, "plain", "utf-8")
    message["to"] = to_email
    message["subject"] = subject

    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

    try:
        logger.info("Sending notification email to %s via Gmail API...", to_email)
        sent_message = (
            service.users()
            .messages()
            .send(userId="me", body={"raw": raw_message})
            .execute()
        )
        logger.info("Notification email sent successfully! Message ID: %s", sent_message.get("id"))
        return sent_message
    except HttpError as error:
        logger.error("Failed to send notification email via Gmail API: %s", error)
        raise

