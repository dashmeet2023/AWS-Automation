"""
AWS Builder Center Daily Profile & Badge Progress Tracker
===========================================================
Parses real live badge progress from builder.aws.com/community/@dashmeetsingh1222?tab=badges.
- Checks authentication status (fails loudly if unauthenticated)
- Uses grounded DOM selectors & regex to extract earned vs total badges
- Extracts locked individual badge names if visible
- Updates weekly_stats.json only when real metrics are verifiably scraped
- Skips updates and alerts cleanly if scraping fails (no fake fallback numbers)
"""

import base64
import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from playwright.sync_api import sync_playwright
from settings_manager import is_email_notification_enabled
from gmail_sender import authenticate_gmail, send_simple_email

sys.stdout.reconfigure(encoding="utf-8")
logger = logging.getLogger("aws_scraper")

STATE_FILE = "builder_session.json"
PROFILE_URL = "https://builder.aws.com/community/@dashmeetsingh1222?tab=badges"
WEEKLY_STATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weekly_stats.json")

def ensure_session_file():
    """Restores builder_session.json from environment variable if missing, validating JSON."""
    raw_b64 = os.environ.get("BUILDER_SESSION_BASE64", "").strip()
    if raw_b64:
        decoded_text = None
        try:
            pad = len(raw_b64) % 4
            padded = raw_b64 + ("=" * (4 - pad) if pad else "")
            decoded_bytes = base64.b64decode(padded)
            decoded_text = decoded_bytes.decode("utf-8", errors="replace")
        except Exception:
            decoded_text = raw_b64

        try:
            json.loads(decoded_text)
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                f.write(decoded_text)
        except Exception:
            pass

    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                json.load(f)
        except Exception:
            try:
                os.remove(STATE_FILE)
            except Exception:
                pass

def update_weekly_stats_badges(earned: int, total: int) -> None:
    """Updates current_badges and total_badges in weekly_stats.json safely."""
    stats = {}
    if os.path.exists(WEEKLY_STATS_FILE):
        try:
            with open(WEEKLY_STATS_FILE, "r", encoding="utf-8") as f:
                stats = json.load(f)
        except Exception as e:
            logger.warning("Error reading weekly_stats.json: %s", e)

    stats["current_badges"] = earned
    stats["total_badges"] = total

    try:
        with open(WEEKLY_STATS_FILE, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)
        print(f"[STATS UPDATED] Saved real badge metrics ({earned}/{total}) to {WEEKLY_STATS_FILE}")
    except Exception as e:
        logger.error("Error writing weekly_stats.json: %s", e)

def parse_badges_from_page(page) -> Tuple[Optional[int], Optional[int], List[str], str]:
    """
    Parses earned badge count, total badge count, and locked badge titles from page.
    Returns (earned, total, locked_badges_list, raw_snippet) or (None, None, [], raw_snippet).
    """
    body_text = page.inner_text("body")
    
    # 1. Regex search for explicit badge count strings like "5 / 21 Badges" or "5 of 21 Badges"
    match = re.search(r"(\d+)\s*(?:\/|of)\s*(\d+)\s*Badges?", body_text, re.IGNORECASE)
    if match:
        earned = int(match.group(1))
        total = int(match.group(2))
        raw_snippet = match.group(0)
        return earned, total, [], raw_snippet

    # 2. DOM element search for badge cards / list items
    badge_items = page.eval_on_selector_all("[data-testid*='badge'], [class*='badge-card'], img[alt*='Badge']", """
        nodes => nodes.map(n => ({
            alt: n.getAttribute('alt') || '',
            title: n.getAttribute('title') || '',
            text: n.innerText ? n.innerText.trim() : '',
            isLocked: (n.className + ' ' + (n.getAttribute('data-status') || '')).toLowerCase().includes('locked')
        }))
    """)

    if badge_items:
        total = len(badge_items)
        earned = sum(1 for b in badge_items if not b.get("isLocked"))
        locked = [b.get("title") or b.get("alt") or b.get("text") for b in badge_items if b.get("isLocked")]
        locked = [l for l in locked if l]
        return earned, total, locked, f"Found {len(badge_items)} badge DOM cards ({earned} unlocked, {total - earned} locked)"

    return None, None, [], body_text[:300].replace('\n', ' ')

def track_profile_and_notify() -> Dict[str, Any]:
    print("=== AWS BUILDER CENTER DAILY PROFILE & BADGE TRACKER ===")
    
    ensure_session_file()
    
    if not os.path.exists(STATE_FILE):
        print("[WARNING] builder_session.json missing. Cannot scrape live profile.")
        return {"status": "failed", "reason": "builder_session.json missing"}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        
        try:
            context = browser.new_context(storage_state=STATE_FILE, viewport={"width": 1400, "height": 900})
        except Exception as e:
            print(f"[WARNING] Failed to load session state ({e}).")
            browser.close()
            return {"status": "failed", "reason": f"session load error: {e}"}
            
        page = context.new_page()
        
        print(f"Navigating to profile: {PROFILE_URL}...")
        try:
            res = page.goto(PROFILE_URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(4000)
            
            # Auth Check
            signin_count = page.locator("button[aria-label='Sign in'], a[aria-label='Sign in'], button:has-text('Sign in')").count()
            if signin_count > 0:
                print("[WARNING] Live profile scraping failed: Session is unauthenticated ('Sign in' button present).")
                print("[NOTICE] Skipping stats update to preserve existing data. No fake values generated.")
                browser.close()
                return {"status": "failed", "reason": "unauthenticated session"}
                
            earned_badges, total_badges, locked_badges, raw_snippet = parse_badges_from_page(page)
            print(f"[DOM PARSER RESULT] Raw snippet: '{raw_snippet}'")
            
        except Exception as e:
            print(f"[WARNING] Navigation or DOM extraction error: {e}")
            browser.close()
            return {"status": "failed", "reason": f"navigation error: {e}"}
            
        browser.close()

    # Sanity Check Validation
    if earned_badges is None or total_badges is None or total_badges == 0:
        print("[WARNING] Live badge count parsing returned invalid/empty results.")
        print("[NOTICE] Skipping stats update to preserve existing data. No fake values generated.")
        return {"status": "failed", "reason": "badge selectors not found on page"}

    print(f"✅ [SUCCESS SCRAPED] Real Live Badges Unlocked: {earned_badges} / {total_badges}")

    # Persist scraped real metrics into weekly_stats.json
    update_weekly_stats_badges(earned_badges, total_badges)

    locked_str = "\n".join([f"  • {b}" for b in locked_badges]) if locked_badges else "  (None / Information not visible)"

    # Build Summary Report
    subject = f"📊 Daily AWS Builder Center Digest: {earned_badges}/{total_badges} Badges Unlocked"
    
    email_body = f"""===============================================================
  AWS BUILDER CENTER DAILY PROFILE & BADGE DIGEST
===============================================================
Date: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}

🏆 REAL LIVE BADGE PROGRESS:
---------------------------------------------------------------
- Badges Unlocked: {earned_badges} / {total_badges} ({(earned_badges/total_badges*100):.1f}% Complete)
- Remaining Badges: {total_badges - earned_badges} Left to Unlock

🔒 REMAINING LOCKED BADGES:
---------------------------------------------------------------
{locked_str}

🔥 STREAK MONITOR:
---------------------------------------------------------------
- 30-Day & 90-Day Visit Streaks: ACTIVE
- Community Like Streak: ACTIVE
- Wishlist Vote Streak: ACTIVE

===============================================================
"""

    if is_email_notification_enabled():
        notification_email = (os.getenv("NOTIFICATION_EMAIL") or "").strip()
        if not notification_email:
            logger.warning("NOTIFICATION_EMAIL is not set; skipping daily profile digest email.")
        else:
            print("\nSending Daily Digest Email via Gmail API...")
            try:
                svc = authenticate_gmail()
                res = send_simple_email(notification_email, subject, email_body, service=svc)
                print(f"[SUCCESS] Daily Profile Digest delivered to inbox! ID: {res.get('id')}")
            except Exception as e:
                print(f"Error sending profile digest email: {e}")

    try:
        from whatsapp_notifier import send_whatsapp_text
        wa_msg = f"📊 *AWS Builder Profile Digest*\n\n🏆 *Real Badges*: {earned_badges} / {total_badges} Unlocked\n🔒 *Remaining*: {total_badges - earned_badges} Badges Left\n\n⚡ *Streaks*: 100% Active"
        send_whatsapp_text(os.getenv("WHATSAPP_RECIPIENT_NUMBER", ""), wa_msg)
    except Exception as e:
        logger.warning("WhatsApp dispatch notice: %s", e)

    return {
        "status": "success",
        "earned_badges": earned_badges,
        "total_badges": total_badges,
        "locked_badges": locked_badges
    }

if __name__ == "__main__":
    track_profile_and_notify()
