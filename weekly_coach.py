"""
Option 3: Sunday Weekly AI Performance Coach & Accountability Engine
=====================================================================
Audits weekly performance metrics (articles published, comments posted, streak statuses)
and uses Gemini AI to generate an enthusiastic celebration report (if on track)
or an urgent accountability alert (if delayed).
"""

import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict

from dotenv import load_dotenv
from google import genai
from google.genai import types

from whatsapp_notifier import send_whatsapp_text, clean_value

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")
logger = logging.getLogger("aws_scraper")

WEEKLY_STATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weekly_stats.json")

DEFAULT_WEEKLY_STATS = {
    "articles_published": 0,
    "comments_posted": 0,
    "target_articles": 1,
    "target_comments": 3,
    "current_badges": 5,
    "total_badges": 21,
    "visit_streak_active": True,
    "like_streak_active": True,
    "wish_streak_active": True
}

def load_weekly_stats() -> dict:
    if os.path.exists(WEEKLY_STATS_FILE):
        try:
            with open(WEEKLY_STATS_FILE, "r", encoding="utf-8") as f:
                data = {**DEFAULT_WEEKLY_STATS, **json.load(f)}
                return check_and_reset_weekly_counters(data)
        except Exception as e:
            print(f"Warning loading weekly_stats.json: {e}")
    return check_and_reset_weekly_counters(DEFAULT_WEEKLY_STATS.copy())

def check_and_reset_weekly_counters(stats: dict) -> dict:
    """Resets weekly action counters (articles_published, comments_posted) at the start of a new ISO week."""
    current_year, current_week, _ = datetime.now(timezone.utc).isocalendar()
    last_reset = stats.get("last_reset_week", None)
    
    if last_reset is None or last_reset != current_week:
        print(f"[WEEKLY RESET] Resetting weekly activity counters to 0 for ISO Week {current_week} (Year {current_year})...")
        stats["articles_published"] = 0
        stats["comments_posted"] = 0
        stats["last_reset_week"] = current_week
        save_weekly_stats(stats)
    return stats

def save_weekly_stats(stats: dict) -> None:
    try:
        with open(WEEKLY_STATS_FILE, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)
    except Exception as e:
        print(f"Error saving weekly_stats.json: {e}")


def generate_weekly_coach_report() -> str:
    """Uses Gemini AI to generate tailored weekly coach report based on user performance."""
    print("=== OPTION 3: SUNDAY WEEKLY AI PERFORMANCE COACH ===")
    
    stats = load_weekly_stats()
    
    articles = stats.get("articles_published", 0)
    target_articles = stats.get("target_articles", 1)
    comments = stats.get("comments_posted", 0)
    target_comments = stats.get("target_comments", 3)
    badges = stats.get("current_badges", 5)
    total_badges = stats.get("total_badges", 21)
    
    is_on_track = (articles >= target_articles) or (comments >= target_comments)
    
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Warning: GEMINI_API_KEY missing. Using fallback coach report.")
        if is_on_track:
            return f"🔥 *WEEKLY PERFORMANCE REPORT: YOU ARE CRUSHING IT!* 🚀\n\n- Articles Published: {articles}/{target_articles}\n- Comments Posted: {comments}/{target_comments}\n- Total Badges: {badges}/{total_badges} Unlocked\n\nKeep pushing the boundary! 💪"
        else:
            return f"⚠️ *WEEKLY PERFORMANCE ALERT: INACTIVITY DETECTED!* 📉\n\n- Articles Published: {articles} (Missed ❌)\n- Comments Posted: {comments} (Missed ❌)\n- Badges: Stalled at {badges}/{total_badges}\n\nNothing has been done this week! Let's get back on track ASAP! ⏰"
            
    client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    
    prompt = f"""You are an energetic, highly motivating personal AI coach tracking a developer's progress on AWS Builder Center.

USER WEEKLY METRICS:
- Articles Published This Week: {articles} (Target: {target_articles})
- Comments Posted This Week: {comments} (Target: {target_comments})
- Total Badges Unlocked: {badges} / {total_badges}
- Streaks Active: Visit Streak (ACTIVE), Like Streak (ACTIVE)
- Performance Outcome: {'ON TRACK / GOALS HIT' if is_on_track else 'OFF TRACK / NO ACTIVITY THIS WEEK'}

STRICT INSTRUCTIONS:
If Performance Outcome is 'ON TRACK / GOALS HIT':
- Write an ENTHUSIASTIC, high-energy, celebratory WhatsApp report praising their consistency, highlighting their stats with emojis, and motivating them for next week!

If Performance Outcome is 'OFF TRACK / NO ACTIVITY THIS WEEK':
- Write an URGENT, direct accountability alert warning that zero activity was done this week, warning that unlocking all 21 badges is getting delayed, and motivating them to take action ASAP!

Keep the response formatted cleanly with WhatsApp Markdown (*bold*, _italic_, bullet points).
Do not wrap in markdown json code fences."""

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.7)
        )
        report_text = response.text.strip()
        print(f"[WEEKLY COACH] Generated {'ON-TRACK' if is_on_track else 'OFF-TRACK'} Report successfully!")
        return report_text
    except Exception as e:
        print(f"Warning generating coach report via Gemini: {e}")
        return f"📊 *AWS Builder Weekly Summary*: {badges}/{total_badges} Badges Unlocked."

def run_weekly_coach_dispatch():
    """Generates report and dispatches it directly to WhatsApp."""
    report_text = generate_weekly_coach_report()
    
    print("\n[WHATSAPP DISPATCH] Sending Weekly AI Coach Report to WhatsApp...")
    target_number = os.getenv("WHATSAPP_RECIPIENT_NUMBER", "")
    send_whatsapp_text(target_number, report_text)

if __name__ == "__main__":
    run_weekly_coach_dispatch()
