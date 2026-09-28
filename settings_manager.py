"""
Settings Manager Module
=======================
Manages user preferences such as email notification toggles and bi-weekly prompt schedules.
"""

import json
import os
import sys

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_settings.json")

DEFAULT_SETTINGS = {
    "email_notifications_enabled": True,
    "last_preference_prompt_date": "",
    "prompt_count_this_week": 0
}

def load_settings() -> dict:
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {**DEFAULT_SETTINGS, **data}
        except Exception as e:
            print(f"Warning loading user_settings.json: {e}")
    return DEFAULT_SETTINGS.copy()

def save_settings(settings: dict) -> None:
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
    except Exception as e:
        print(f"Error saving user_settings.json: {e}")

def set_email_notifications(enabled: bool) -> None:
    settings = load_settings()
    settings["email_notifications_enabled"] = enabled
    save_settings(settings)
    print(f"[SETTINGS] Email notifications set to: {enabled}")

def is_email_notification_enabled() -> bool:
    settings = load_settings()
    return settings.get("email_notifications_enabled", True)

if __name__ == "__main__":
    print("Testing Settings Manager...")
    print("Email Notifications Enabled?", is_email_notification_enabled())
