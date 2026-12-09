"""
Interactive WhatsApp Webhook Server
=====================================
Listens for incoming WhatsApp messages and PDF attachments from Meta Cloud API.
- Verified for Meta Webhook Handshake (GET /webhook)
- Auto-processes PDF uploads into AWS Builder Center Articles (POST /webhook)
- Handles email notification preference toggles (YES / NO)
"""

import hashlib
import hmac
import json
import logging
import os
import re
import sys
import threading
from typing import Dict, Any, Optional

from dotenv import load_dotenv
from flask import Flask, request, jsonify

from whatsapp_notifier import send_whatsapp_text, send_whatsapp_interactive_buttons, download_whatsapp_media, clean_value
from settings_manager import set_email_notifications, is_email_notification_enabled
from publish_article import process_pdf_and_publish
from bot_brain import generate_smart_bot_response

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("whatsapp_webhook")

app = Flask(__name__)

VERIFY_TOKEN = clean_value(os.getenv("WHATSAPP_VERIFY_TOKEN"))
if not VERIFY_TOKEN:
    raise RuntimeError("WHATSAPP_VERIFY_TOKEN environment variable must be set.")

UPLOADS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(UPLOADS_DIR, exist_ok=True)

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def _normalize_phone_number(number: Optional[str]) -> str:
    """Normalize phone numbers by stripping quotes, '+', spaces, and dashes."""
    if not number or not isinstance(number, str):
        return ""
    return clean_value(number).replace("+", "").replace(" ", "").replace("-", "").strip()


def _sanitize_identifier(val: Optional[str]) -> str:
    """Sanitize a media identifier to safe characters [A-Za-z0-9._-]."""
    if not val or not isinstance(val, str):
        return ""
    base_val = os.path.basename(val.replace("\\", "/").strip())
    return SAFE_FILENAME_RE.sub("_", base_val).lstrip(".")


def sanitize_pdf_filename(filename: Optional[str]) -> Optional[str]:
    """
    Sanitize an incoming attachment filename with os.path.basename and allow only
    [A-Za-z0-9._-], requiring a non-empty stem and .pdf extension.
    """
    if not filename or not isinstance(filename, str):
        return None
    base_name = os.path.basename(filename.replace("\\", "/").strip())
    sanitized = SAFE_FILENAME_RE.sub("_", base_name).lstrip(".")
    if not sanitized or not sanitized.lower().endswith(".pdf"):
        return None
    stem, _ = os.path.splitext(sanitized)
    if not stem or stem in (".", ".."):
        return None
    return sanitized


def verify_meta_signature(raw_body: bytes, signature_header: Optional[str]) -> bool:
    """Verify Meta's X-Hub-Signature-256 header using HMAC-SHA256 and WHATSAPP_APP_SECRET."""
    app_secret = clean_value(os.getenv("WHATSAPP_APP_SECRET"))
    if not app_secret:
        logger.error("WHATSAPP_APP_SECRET is not configured; rejecting webhook request.")
        return False
    if not signature_header or not isinstance(signature_header, str):
        return False
    signature_header = signature_header.strip()
    if not signature_header.startswith("sha256="):
        return False
    expected_digest = hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    expected_signature = f"sha256={expected_digest}"
    return hmac.compare_digest(
        signature_header.encode("utf-8"),
        expected_signature.encode("utf-8"),
    )

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "status": "online",
        "service": "AWS Builder Center Interactive WhatsApp Webhook Bot",
        "version": "1.0.0"
    })

@app.route("/webhook", methods=["GET"])
def verify_webhook():
    """
    Meta WhatsApp Webhook Handshake Verification.
    Meta makes a GET request to verify the token during webhook configuration.
    """
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    logger.info("Received GET /webhook verification request. Mode: %s", mode)

    if (
        mode == "subscribe"
        and VERIFY_TOKEN
        and token
        and hmac.compare_digest(token.encode("utf-8"), VERIFY_TOKEN.encode("utf-8"))
    ):
        logger.info("Webhook verification SUCCESS! Returning challenge.")
        return challenge or "", 200
    else:
        logger.warning("Webhook verification FAILED.")
        return "Verification token mismatch", 403

def async_process_pdf(sender: str, media_id: str, filename: str):
    """Background worker to download and process incoming WhatsApp PDFs."""
    try:
        safe_filename = sanitize_pdf_filename(filename)
        safe_media_id = _sanitize_identifier(media_id)
        if not safe_filename or not safe_media_id:
            logger.warning("Invalid PDF filename or media_id in async_process_pdf; aborting.")
            send_whatsapp_text(sender, "❌ *Error*: Invalid PDF attachment filename or media ID.")
            return

        uploads_root = os.path.abspath(UPLOADS_DIR)
        save_path = os.path.abspath(os.path.join(uploads_root, f"wa_{safe_media_id}_{safe_filename}"))
        if os.path.commonpath([uploads_root, save_path]) != uploads_root:
            logger.warning("Blocked path traversal attempt in async_process_pdf.")
            send_whatsapp_text(sender, "❌ *Error*: Invalid PDF attachment path.")
            return

        logger.info("Downloading media %s to %s...", safe_media_id, save_path)
        
        success = download_whatsapp_media(safe_media_id, save_path)
        if not success:
            send_whatsapp_text(sender, f"❌ *Error*: Could not download PDF attachment `{safe_filename}` from Meta servers.")
            return

        send_whatsapp_text(sender, f"🧠 *Gemini AI*: Extracted text from `{safe_filename}`. Formatting technical article and launching Playwright publisher... ⚡")

        # Run end-to-end PDF publish pipeline
        result = process_pdf_and_publish(save_path, custom_title=f"Article from {safe_filename}")
        
        pub_title = result.get("title", "New Tech Article")
        pub_url = result.get("url", "https://builder.aws.com")

        send_whatsapp_text(sender, f"✅ *SUCCESS!* Article Published:\n\n📌 *{pub_title}*\n🔗 {pub_url}")
    except Exception as e:
        logger.error("Error processing incoming WhatsApp PDF: %s", e)
        send_whatsapp_text(sender, f"⚠️ *Error processing PDF*: {str(e)}")

@app.route("/webhook", methods=["POST"])
def receive_message():
    """
    Meta WhatsApp Webhook Event Receiver.
    Processes incoming text messages (YES/NO/STATUS) and document attachments (.pdf).
    """
    raw_body = request.get_data()
    sig_header = request.headers.get("X-Hub-Signature-256")
    if not verify_meta_signature(raw_body, sig_header):
        logger.warning("Rejected POST /webhook request due to missing or invalid X-Hub-Signature-256.")
        return jsonify({"error": "Invalid signature"}), 403

    data = request.get_json(silent=True)
    logger.info("Incoming Webhook Event Payload: %s", json.dumps(data, indent=2))

    if not isinstance(data, dict) or not data:
        return jsonify({"status": "no data"}), 400

    allowed_sender = _normalize_phone_number(os.getenv("WHATSAPP_RECIPIENT_NUMBER"))

    try:
        entries = data.get("entry", [])
        for entry in entries:
            changes = entry.get("changes", [])
            for change in changes:
                value = change.get("value", {})
                messages = value.get("messages", [])

                for msg in messages:
                    sender = msg.get("from")
                    msg_type = msg.get("type")
                    normalized_sender = _normalize_phone_number(sender)

                    if (
                        not allowed_sender
                        or not normalized_sender
                        or not hmac.compare_digest(
                            normalized_sender.encode("utf-8"),
                            allowed_sender.encode("utf-8"),
                        )
                    ):
                        logger.warning("Ignoring message from unauthorized sender: %s", sender)
                        continue

                    logger.info("Processing incoming message from %s (type: %s)", sender, msg_type)

                    # 1. Handle PDF Document Uploads
                    if msg_type == "document":
                        doc = msg.get("document", {})
                        media_id = doc.get("id")
                        raw_filename = doc.get("filename", "document.pdf")
                        safe_filename = sanitize_pdf_filename(raw_filename)
                        safe_media_id = _sanitize_identifier(media_id)

                        if not safe_filename or not safe_media_id:
                            logger.warning("Rejected invalid or non-PDF document upload: filename=%r", raw_filename)
                            send_whatsapp_text(sender, "❌ *Unsupported File*: Please attach a valid `.pdf` document.")
                            continue

                        send_whatsapp_text(sender, f"📥 *PDF Received!* (`{safe_filename}`)\nStarting Gemini AI Article Generation pipeline...")

                        # Process in background thread so Meta gets immediate HTTP 200
                        t = threading.Thread(target=async_process_pdf, args=(sender, safe_media_id, safe_filename))
                        t.start()

                    # 2. Handle Interactive Button Click Events
                    elif msg_type == "interactive":
                        interactive_obj = msg.get("interactive", {})
                        reply_obj = interactive_obj.get("button_reply", {})
                        btn_id = reply_obj.get("id", "")
                        btn_title = reply_obj.get("title", "")

                        logger.info("Interactive Button Clicked: id='%s', title='%s'", btn_id, btn_title)

                        if btn_id == "btn_enable_email" or "ENABLE" in btn_title.upper():
                            set_email_notifications(True)
                            confirm_msg = "✅ *Email Notifications Enabled!*\n\nYour Gmail inbox will receive daily status digests and challenge updates."
                            buttons = [
                                {"id": "btn_disable_email", "title": "🔕 Disable Emails"},
                                {"id": "btn_upload_pdf", "title": "📄 Upload PDF"},
                                {"id": "btn_check_status", "title": "📊 Check Status"}
                            ]
                            send_whatsapp_interactive_buttons(sender, confirm_msg, buttons)

                        elif btn_id == "btn_disable_email" or "DISABLE" in btn_title.upper():
                            set_email_notifications(False)
                            confirm_msg = "🔕 *Email Notifications Disabled!*\n\nGmail inbox notifications are stopped.\n\n*Note*: Your 24/7 cloud daily streak completion and WhatsApp reports remain 100% active!"
                            buttons = [
                                {"id": "btn_enable_email", "title": "📧 Enable Emails"},
                                {"id": "btn_upload_pdf", "title": "📄 Upload PDF"},
                                {"id": "btn_check_status", "title": "📊 Check Status"}
                            ]
                            send_whatsapp_interactive_buttons(sender, confirm_msg, buttons)

                        elif btn_id == "btn_upload_pdf" or "UPLOAD" in btn_title.upper() or "PDF" in btn_title.upper():
                            prompt_msg = "📤 *Ready for PDF Upload!*\n\nPlease attach and send your `.pdf` file in this chat now.\n\nOnce attached, Gemini AI will format it and Playwright will publish it to AWS Builder Center! 🚀"
                            send_whatsapp_text(sender, prompt_msg)

                        elif btn_id == "btn_check_status" or "STATUS" in btn_title.upper():
                            current_setting = "ENABLED ✅" if is_email_notification_enabled() else "DISABLED 🔕"
                            status_msg = f"📊 *AWS Builder Assistant Status*\n\n📧 *Email Digests*: {current_setting}\n⚡ *Visit & Wishlist Streaks*: 100% Active\n🧥 *Jacket Swag Engine*: Live in Cloud"
                            buttons = [
                                {"id": "btn_upload_pdf", "title": "📄 Upload PDF"},
                                {"id": "btn_toggle_email", "title": "📧 Toggle Email"},
                            ]
                            send_whatsapp_interactive_buttons(sender, status_msg, buttons)

                    # 3. Handle Text Messages via Gemini AI Conversational Engine
                    elif msg_type == "text":
                        raw_query = msg.get("text", {}).get("body", "").strip()
                        body_upper = raw_query.upper()

                        if body_upper in ("YES", "ENABLE", "ENABLE EMAILS"):
                            set_email_notifications(True)
                            confirm_msg = "✅ *Email Notifications Enabled!*\n\nYour Gmail inbox will receive daily status digests and challenge updates."
                            buttons = [
                                {"id": "btn_disable_email", "title": "🔕 Disable Emails"},
                                {"id": "btn_upload_pdf", "title": "📄 Upload PDF"},
                                {"id": "btn_check_status", "title": "📊 Check Status"}
                            ]
                            send_whatsapp_interactive_buttons(sender, confirm_msg, buttons)
                        elif body_upper in ("NO", "DISABLE", "DISABLE EMAILS"):
                            set_email_notifications(False)
                            confirm_msg = "🔕 *Email Notifications Disabled!*\n\nGmail inbox notifications are stopped.\n\n*Note*: Your 24/7 cloud daily streak completion and WhatsApp reports remain 100% active!"
                            buttons = [
                                {"id": "btn_enable_email", "title": "📧 Enable Emails"},
                                {"id": "btn_upload_pdf", "title": "📄 Upload PDF"},
                                {"id": "btn_check_status", "title": "📊 Check Status"}
                            ]
                            send_whatsapp_interactive_buttons(sender, confirm_msg, buttons)
                        else:
                            logger.info("Routing query to Gemini AI Bot Brain: '%s'", raw_query)
                            ai_res = generate_smart_bot_response(raw_query)
                            send_whatsapp_interactive_buttons(sender, ai_res["text"], ai_res["buttons"])



    except Exception as e:
        logger.error("Error parsing webhook payload: %s", e)

    # Return HTTP 200 immediately to acknowledge receipt to Meta
    return jsonify({"status": "received"}), 200

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"🚀 Starting Interactive WhatsApp Webhook Server on port {port}...")
    print(f"🌐 Webhook URL Path: http://localhost:{port}/webhook")
    app.run(host="0.0.0.0", port=port, debug=False)
