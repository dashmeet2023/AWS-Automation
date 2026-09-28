"""
Interactive WhatsApp Webhook Server
=====================================
Listens for incoming WhatsApp messages and PDF attachments from Meta Cloud API.
- Verified for Meta Webhook Handshake (GET /webhook)
- Auto-processes PDF uploads into AWS Builder Center Articles (POST /webhook)
- Handles email notification preference toggles (YES / NO)
"""

import json
import logging
import os
import sys
import threading
from typing import Dict, Any

from dotenv import load_dotenv
from flask import Flask, request, jsonify

from whatsapp_notifier import send_whatsapp_text, download_whatsapp_media, clean_value
from settings_manager import set_email_notifications, is_email_notification_enabled
from publish_article import process_pdf_and_publish

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("whatsapp_webhook")

app = Flask(__name__)

VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "aws_builder_webhook_secret_2026")
UPLOADS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(UPLOADS_DIR, exist_ok=True)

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

    logger.info("Received GET /webhook verification request. Mode: %s, Token: %s", mode, token)

    if mode == "subscribe" and token == VERIFY_TOKEN:
        logger.info("Webhook verification SUCCESS! Returning challenge.")
        return challenge, 200
    else:
        logger.warning("Webhook verification FAILED. Expected token: %s, got: %s", VERIFY_TOKEN, token)
        return "Verification token mismatch", 403

def async_process_pdf(sender: str, media_id: str, filename: str):
    """Background worker to download and process incoming WhatsApp PDFs."""
    try:
        save_path = os.path.join(UPLOADS_DIR, f"wa_{media_id}_{filename}")
        logger.info("Downloading media %s to %s...", media_id, save_path)
        
        success = download_whatsapp_media(media_id, save_path)
        if not success:
            send_whatsapp_text(sender, f"❌ *Error*: Could not download PDF attachment `{filename}` from Meta servers.")
            return

        send_whatsapp_text(sender, f"🧠 *Gemini AI*: Extracted text from `{filename}`. Formatting technical article and launching Playwright publisher... ⚡")

        # Run end-to-end PDF publish pipeline
        result = process_pdf_and_publish(save_path, custom_title=f"Article from {filename}")
        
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
    data = request.get_json()
    logger.info("Incoming Webhook Event Payload: %s", json.dumps(data, indent=2))

    if not data:
        return jsonify({"status": "no data"}), 400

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

                    logger.info("Processing incoming message from %s (type: %s)", sender, msg_type)

                    # 1. Handle PDF Document Uploads
                    if msg_type == "document":
                        doc = msg.get("document", {})
                        media_id = doc.get("id")
                        filename = doc.get("filename", "document.pdf")
                        mime_type = doc.get("mime_type", "")

                        send_whatsapp_text(sender, f"📥 *PDF Received!* (`{filename}`)\nStarting Gemini AI Article Generation pipeline...")

                        # Process in background thread so Meta gets immediate HTTP 200
                        t = threading.Thread(target=async_process_pdf, args=(sender, media_id, filename))
                        t.start()

                    # 2. Handle Text Messages (YES / NO / STATUS / HELP)
                    elif msg_type == "text":
                        body = msg.get("text", {}).get("body", "").strip().upper()

                        if body == "YES":
                            set_email_notifications(True)
                            send_whatsapp_text(sender, "✅ *Preferences Updated!*\nGmail Email Notifications have been *ENABLED*. You will receive daily digests in your inbox.")
                        elif body == "NO":
                            set_email_notifications(False)
                            send_whatsapp_text(sender, "🔕 *Preferences Updated!*\nGmail Email Notifications have been *DISABLED*.\n\n*Note*: Your 24/7 cloud daily streak completion and WhatsApp reports remain 100% active!")
                        elif body in ("STATUS", "STREAK", "HELP"):
                            current_setting = "ENABLED ✅" if is_email_notification_enabled() else "DISABLED 🔕"
                            help_msg = f"""🤖 *AWS Builder Assistant Bot Status*

📊 *Email Notifications*: {current_setting}
⚡ *Daily Streaks*: ACTIVE (30-Day & 90-Day Visit, Like, Wishlist)
🧥 *Jacket Swag Radar*: RUNNING (24/7 Cloud Engine)

💬 *Available Commands*:
• Reply *YES* - Enable Gmail Email Digests
• Reply *NO* - Silence Gmail Notifications (WhatsApp stays active)
• *Send any PDF* - Auto-publish to AWS Builder Center!"""
                            send_whatsapp_text(sender, help_msg)
                        else:
                            reply_msg = f"🤖 Received: '{msg.get('text', {}).get('body')}'\n\nSend a *.pdf file* to publish an article, or reply *YES*, *NO*, or *STATUS*."
                            send_whatsapp_text(sender, reply_msg)

    except Exception as e:
        logger.error("Error parsing webhook payload: %s", e)

    # Return HTTP 200 immediately to acknowledge receipt to Meta
    return jsonify({"status": "received"}), 200

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"🚀 Starting Interactive WhatsApp Webhook Server on port {port}...")
    print(f"🔑 Webhook Verification Token: '{VERIFY_TOKEN}'")
    print(f"🌐 Webhook URL Path: http://localhost:{port}/webhook")
    app.run(host="0.0.0.0", port=port, debug=False)
