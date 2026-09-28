"""
Meta WhatsApp Cloud API Integration Module
============================================
Handles sending daily updates, interactive poll messages, PDF processing,
and weekly performance reports via Meta's Official WhatsApp Cloud API.
"""

import json
import logging
import os
import sys
import requests
from typing import Any, Optional, Dict

sys.stdout.reconfigure(encoding="utf-8")
logger = logging.getLogger("aws_scraper")

# Meta WhatsApp Cloud API credentials (loaded from env)
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_RECIPIENT_NUMBER = os.getenv("WHATSAPP_RECIPIENT_NUMBER", "")

GRAPH_API_URL = f"https://graph.facebook.com/v20.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"

def send_whatsapp_text(to_number: str, text_body: str) -> Dict[str, Any]:
    """
    Send a plain text or formatted Markdown message to a WhatsApp number.
    """
    token = os.getenv("WHATSAPP_TOKEN", WHATSAPP_TOKEN)
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", WHATSAPP_PHONE_NUMBER_ID)
    target_number = to_number or os.getenv("WHATSAPP_RECIPIENT_NUMBER", WHATSAPP_RECIPIENT_NUMBER)

    if not token or not phone_id or not target_number:
        logger.warning("WhatsApp API credentials missing. Skipping WhatsApp dispatch.")
        return {"error": "Missing WhatsApp credentials"}

    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": target_number.replace("+", "").replace(" ", "").replace("-", ""),
        "type": "text",
        "text": {
            "preview_url": True,
            "body": text_body,
        },
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        res_data = response.json()
        if response.status_code in (200, 201):
            logger.info("Successfully sent WhatsApp message to %s (ID: %s)", target_number, res_data.get("messages", [{}])[0].get("id"))
        else:
            logger.error("Failed to send WhatsApp message: %s", res_data)
        return res_data
    except Exception as e:
        logger.error("Error sending WhatsApp message: %s", e)
        return {"error": str(e)}

def download_whatsapp_media(media_id: str, save_path: str) -> bool:
    """
    Download a PDF file or media document sent by the user on WhatsApp.
    """
    token = os.getenv("WHATSAPP_TOKEN", WHATSAPP_TOKEN)
    if not token or not media_id:
        return False

    try:
        # Step 1: Retrieve media URL
        meta_url = f"https://graph.facebook.com/v20.0/{media_id}"
        headers = {"Authorization": f"Bearer {token}"}
        res = requests.get(meta_url, headers=headers, timeout=10)
        media_url = res.json().get("url")

        if not media_url:
            logger.error("Could not retrieve media URL from Meta API: %s", res.json())
            return False

        # Step 2: Download binary content
        media_res = requests.get(media_url, headers=headers, timeout=30)
        if media_res.status_code == 200:
            with open(save_path, "wb") as f:
                f.write(media_res.content)
            logger.info("Successfully downloaded WhatsApp PDF/Media to %s", save_path)
            return True
        else:
            logger.error("Failed to download media binary: %d", media_res.status_code)
            return False
    except Exception as e:
        logger.error("Error downloading WhatsApp media: %s", e)
        return False

if __name__ == "__main__":
    print("Testing WhatsApp Notifier module...")
    if WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_RECIPIENT_NUMBER:
        test_msg = "🤖 *AWS Builder AI Assistant Connection Test*\n\nYour Meta WhatsApp Cloud API setup is working perfectly! 🚀"
        res = send_whatsapp_text(WHATSAPP_RECIPIENT_NUMBER, test_msg)
        print("Response:", json.dumps(res, indent=2))
    else:
        print("Set WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID, and WHATSAPP_RECIPIENT_NUMBER in .env to test.")
