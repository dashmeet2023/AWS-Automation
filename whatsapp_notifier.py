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

from dotenv import load_dotenv

# Load environment variables from .env file if present
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8")
logger = logging.getLogger("aws_scraper")

def clean_value(val: Optional[str]) -> str:
    if not val:
        return ""
    return str(val).strip(' "\'\r\n\t')

def send_whatsapp_template(to_number: str, template_name: str = "hello_world", lang_code: str = "en_US") -> Dict[str, Any]:
    """
    Send a pre-approved Meta WhatsApp Template message (guaranteed delivery in test & production).
    """
    token = clean_value(os.getenv("WHATSAPP_TOKEN"))
    phone_id = clean_value(os.getenv("WHATSAPP_PHONE_NUMBER_ID"))
    target_number = clean_value(to_number) or clean_value(os.getenv("WHATSAPP_RECIPIENT_NUMBER"))

    if not token or not phone_id or not target_number:
        return {"error": "Missing WhatsApp credentials"}

    clean_number = target_number.replace("+", "").replace(" ", "").replace("-", "").strip()

    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_number,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {
                "code": lang_code
            }
        }
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=20)
        res_data = response.json()
        print(f"[WHATSAPP TEMPLATE RESPONSE] HTTP {response.status_code}: {json.dumps(res_data)}")
        return res_data
    except Exception as e:
        print(f"[WHATSAPP TEMPLATE EXCEPTION] Error: {e}")
        return {"error": str(e)}

def send_whatsapp_text(to_number: str, text_body: str) -> Dict[str, Any]:
    """
    Send a plain text or formatted Markdown message to a WhatsApp number.
    Falls back to template dispatch if freeform text is restricted.
    """
    token = clean_value(os.getenv("WHATSAPP_TOKEN"))
    phone_id = clean_value(os.getenv("WHATSAPP_PHONE_NUMBER_ID"))
    target_number = clean_value(to_number) or clean_value(os.getenv("WHATSAPP_RECIPIENT_NUMBER"))

    print(f"[WHATSAPP DISPATCH] Preparing message to: '{target_number}' (Phone ID: '{phone_id}')")

    if not token or not phone_id or not target_number:
        msg = f"WhatsApp API credentials missing (token: {bool(token)}, phone_id: {bool(phone_id)}, target: {bool(target_number)}). Skipping WhatsApp dispatch."
        print(f"[WHATSAPP NOTICE] {msg}")
        return {"error": msg}

    clean_number = target_number.replace("+", "").replace(" ", "").replace("-", "").strip()

    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_number,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": text_body,
        },
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=20)
        res_data = response.json()
        print(f"[WHATSAPP RESPONSE] HTTP {response.status_code}: {json.dumps(res_data)}")
        
        # If text dispatch returned error or was restricted, send template notice
        if response.status_code not in (200, 201) or "error" in res_data:
            print("[WHATSAPP FALLBACK] Attempting Meta Template dispatch...")
            send_whatsapp_template(clean_number)
        else:
            msg_id = res_data.get("messages", [{}])[0].get("id")
            print(f"[WHATSAPP SUCCESS] Delivered text to {clean_number}! Message ID: {msg_id}")
            
        return res_data
    except Exception as e:
        print(f"[WHATSAPP EXCEPTION] Error calling Meta API: {e}")
        return {"error": str(e)}

def send_whatsapp_interactive_buttons(
    to_number: str,
    body_text: str,
    buttons: list,
    header_text: Optional[str] = "🤖 AWS Builder Assistant",
    footer_text: Optional[str] = "AWS Builder Center Cloud Automation"
) -> Dict[str, Any]:
    """
    Send an interactive button message to WhatsApp (max 3 buttons).
    buttons format: [{"id": "btn_yes", "title": "📧 Enable Emails"}, ...]
    """
    token = clean_value(os.getenv("WHATSAPP_TOKEN"))
    phone_id = clean_value(os.getenv("WHATSAPP_PHONE_NUMBER_ID"))
    target_number = clean_value(to_number) or clean_value(os.getenv("WHATSAPP_RECIPIENT_NUMBER"))

    if not token or not phone_id or not target_number:
        return {"error": "Missing WhatsApp credentials"}

    clean_number = target_number.replace("+", "").replace(" ", "").replace("-", "").strip()

    formatted_buttons = []
    for btn in buttons[:3]:  # Meta WhatsApp enforces max 3 buttons
        formatted_buttons.append({
            "type": "reply",
            "reply": {
                "id": str(btn["id"]),
                "title": str(btn["title"])[:20]  # Title limit is 20 chars
            }
        })

    clean_body = body_text[:1000] if len(body_text) > 1000 else body_text

    interactive_obj = {
        "type": "button",
        "body": {"text": clean_body},
        "action": {"buttons": formatted_buttons}
    }


    if header_text:
        interactive_obj["header"] = {"type": "text", "text": header_text}
    if footer_text:
        interactive_obj["footer"] = {"text": footer_text}

    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_number,
        "type": "interactive",
        "interactive": interactive_obj
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=20)
        res_data = response.json()
        print(f"[WHATSAPP BUTTON RESPONSE] HTTP {response.status_code}: {json.dumps(res_data)}")
        if response.status_code not in (200, 201) or "error" in res_data:
            print("[WHATSAPP BUTTON FALLBACK] Falling back to plain text with guidance...")
            text_fallback = f"{body_text}\n\nAvailable commands:\n" + "\n".join([f"• Reply '{b['title']}'" for b in buttons])
            send_whatsapp_text(clean_number, text_fallback)
        else:
            msg_id = res_data.get("messages", [{}])[0].get("id")
            print(f"[WHATSAPP BUTTON SUCCESS] Delivered interactive buttons! Message ID: {msg_id}")
        return res_data
    except Exception as e:
        print(f"[WHATSAPP BUTTON EXCEPTION] Error: {e}")
        return {"error": str(e)}

def download_whatsapp_media(media_id: str, save_path: str) -> bool:

    """
    Download a PDF file or media document sent by the user on WhatsApp.
    """
    token = clean_value(os.getenv("WHATSAPP_TOKEN"))
    if not token or not media_id:
        return False

    try:
        meta_url = f"https://graph.facebook.com/v20.0/{media_id}"
        headers = {"Authorization": f"Bearer {token}"}
        res = requests.get(meta_url, headers=headers, timeout=10)
        media_url = res.json().get("url")

        if not media_url:
            logger.error("Could not retrieve media URL from Meta API: %s", res.json())
            return False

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
    token = clean_value(os.getenv("WHATSAPP_TOKEN"))
    phone_id = clean_value(os.getenv("WHATSAPP_PHONE_NUMBER_ID"))
    target = clean_value(os.getenv("WHATSAPP_RECIPIENT_NUMBER"))
    if token and phone_id and target:
        test_msg = "🤖 *AWS Builder AI Assistant Connection Test*\n\nYour Meta WhatsApp Cloud API setup is working perfectly! 🚀"
        res = send_whatsapp_text(target, test_msg)
        print("Response:", json.dumps(res, indent=2))
    else:
        print("Set WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID, and WHATSAPP_RECIPIENT_NUMBER in .env to test.")
