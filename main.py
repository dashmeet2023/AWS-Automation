"""
AWS Builder Center — Production Challenge Pipeline
===================================================
Production orchestration script for automated, unattended execution
(locally or via CI/CD like GitHub Actions).

Pipeline Stages:
1. Scrape listing pages (builder.aws.com) using Playwright
2. Filter for actionable challenges (filters.py)
3. Change detection: compare against seen_challenges.json (tracker.py)
4. For each NEW challenge:
   a. Scrape full challenge detail text (scraper.py)
   b. Extract structured metadata as JSON via Gemini (gemini_extract.py)
   c. Generate actionable implementation plan via Gemini (gemini_plan.py)
   d. Dispatch formatted alert email via Gmail API (gmail_sender.py)
   e. Persist newly seen challenge ID to seen_challenges.json (tracker.py)

Default behavior (no flags): Full production run.
Optional flags for manual testing:
    --dry-run   Preview run without saving to seen_challenges.json
    --no-email  Run pipeline without sending email notifications
    --force     Force re-processing of actionable challenges even if seen
    --email     Override recipient email address
"""

import argparse
import io
import json
import logging
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

# Load environment variables from .env if present
load_dotenv()

from filters import ACTIONABLE_KEYWORDS, is_actionable_challenge
from gemini_extract import extract_challenge_details
from gemini_plan import generate_implementation_plan
from gmail_sender import (
    GmailAuthExpiredError,
    authenticate_gmail,
    is_jacket_challenge,
    send_challenge_email,
    send_simple_email,
)
from scraper import scrape_challenge_detail, scrape_challenge_listing
from tracker import (
    filter_new_challenges,
    load_health_state,
    load_seen_challenges,
    save_health_state,
    save_seen_challenge,
)

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("aws_pipeline")


def run_pipeline() -> int:
    """
    Execute the unattended challenge automation pipeline.

    Returns:
        Exit code: 0 on success, 1 on critical failure.
    """
    # --- Parse arguments ---
    parser = argparse.ArgumentParser(
        description="AWS Builder Center automated challenge detection & notification pipeline"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview new challenges without updating seen_challenges.json",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-processing and extraction of actionable challenges even if already seen",
    )
    parser.add_argument(
        "--no-email",
        action="store_true",
        help="Skip sending email alerts (useful for dry runs)",
    )
    parser.add_argument(
        "--email",
        type=str,
        default=None,
        help="Override recipient email address (defaults to NOTIFICATION_EMAIL env var)",
    )
    args = parser.parse_args()

    # Force UTF-8 on Windows
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    print("=" * 65)
    print("  AWS BUILDER CHALLENGE AUTOMATION PIPELINE")
    if args.dry_run:
        print("  MODE: DRY RUN (seen state will not be persisted)")
    if args.force:
        print("  MODE: FORCE (processing existing actionable challenges)")
    if args.no_email:
        print("  MODE: NO-EMAIL (email dispatch disabled)")
    print("=" * 65)
    print()

    # Determine recipient email
    recipient_email = args.email or os.getenv("NOTIFICATION_EMAIL")
    if not args.no_email and not recipient_email:
        logger.warning(
            "NOTIFICATION_EMAIL is not configured in environment or CLI. "
            "Emails will be skipped unless --email or NOTIFICATION_EMAIL is provided."
        )

    # -----------------------------------------------------------------------
    # PRE-FLIGHT CHECK: Validate Gmail API authentication upfront
    # -----------------------------------------------------------------------
    if not args.no_email and recipient_email:
        print("[PRE-FLIGHT] Validating Gmail API authentication...")
        try:
            authenticate_gmail()
            print("             [Gmail authentication verified successfully]")
            print()
        except GmailAuthExpiredError as e:
            logger.critical("FATAL: %s", e)
            print("\n" + "!" * 70)
            print("  CRITICAL ERROR: Gmail authentication failed pre-flight check!")
            print(f"  {e}")
            print("!" * 70 + "\n")
            return 1
        except Exception as e:
            logger.critical("FATAL: Unexpected Gmail authentication failure: %s", e)
            print("\n" + "!" * 70)
            print(f"  CRITICAL ERROR: Gmail authentication failed pre-flight check: {e}")
            print("!" * 70 + "\n")
            return 1

    # -----------------------------------------------------------------------
    # STAGE 1: Scrape listing pages
    # -----------------------------------------------------------------------
    print("[1/4] Scraping AWS Builder Center listing pages...")
    try:
        all_items = scrape_challenge_listing()
        print(f"      Successfully scraped {len(all_items)} total content items.")
    except Exception as e:
        logger.error("Scraper failed catastrophically: %s", e)
        return 1

    if not all_items:
        logger.warning("No items scraped from listing pages. Check network/layout.")
        health = load_health_state()
        consecutive = health.get("consecutive_zero_scrapes", 0) + 1
        health["consecutive_zero_scrapes"] = consecutive
        if not args.dry_run:
            save_health_state(health)
        print(f"      [HEALTH] Consecutive zero scrapes: {consecutive}")

        if consecutive >= 2:
            warning_msg = (
                "AWS Builder Challenge scraper has returned 0 items for 2+ consecutive runs "
                "— the site may have changed layout. Check the scraper."
            )
            print("      [HEALTH WARNING] Threshold reached (>=2). Dispatching alert email...")
            if not args.no_email and recipient_email:
                try:
                    send_simple_email(
                        to_email=recipient_email,
                        subject="AWS Alert: Scraper returned 0 items for 2+ consecutive runs",
                        body_text=warning_msg,
                    )
                    print("      [HEALTH WARNING] Warning email sent successfully.")
                except Exception as e:
                    logger.error("Failed to send scraper health warning email: %s", e)
            elif args.no_email:
                print("      [HEALTH WARNING] --no-email active; skipped sending warning email.")
            else:
                print("      [HEALTH WARNING] No recipient email configured; skipped sending warning email.")

        return 0

    # Successful scrape (items > 0): reset consecutive count and update last_success
    health = load_health_state()
    health["consecutive_zero_scrapes"] = 0
    health["last_success"] = datetime.now(timezone.utc).isoformat()
    if not args.dry_run:
        save_health_state(health)
    print(f"      [HEALTH] Reset consecutive_zero_scrapes to 0 (last_success: {health['last_success']})")

    print()

    # -----------------------------------------------------------------------
    # STAGE 2: Filter and change detection
    # -----------------------------------------------------------------------
    print("[2/4] Filtering for actionable challenges and detecting new items...")
    print(f"      Filter keywords: {ACTIONABLE_KEYWORDS}")

    actionable_items = [item for item in all_items if is_actionable_challenge(item)]
    print(f"      Actionable challenges found: {len(actionable_items)}")

    seen_ids = load_seen_challenges()
    print(f"      Previously seen challenge IDs: {len(seen_ids)}")

    if args.force:
        target_challenges = actionable_items
        print(f"      Target challenges to process (--force active): {len(target_challenges)}")
    else:
        target_challenges = [
            item for item in actionable_items if item["challenge_id"] not in seen_ids
        ]
        print(f"      NEW (unseen) challenges to process: {len(target_challenges)}")

    print()

    # -----------------------------------------------------------------------
    # STAGE 3 & 4: Deep scrape, Gemini extraction, planning, and notification
    # -----------------------------------------------------------------------
    print("[3/4] Processing target challenges...")
    print("-" * 65)

    if not target_challenges:
        print("      [OK] No new challenges to process. State is up to date.")
        print()
        print("=" * 65)
        print("  Pipeline finished cleanly.")
        print("=" * 65)
        return 0

    has_errors = False
    processed_count = 0
    now = datetime.now(timezone.utc).isoformat()

    for i, ch in enumerate(target_challenges, 1):
        ch_title = ch.get("title", "Untitled Challenge")
        ch_url = ch.get("url", "")
        ch_id = ch.get("challenge_id", "")

        print(f"\n>>> PROCESSING CHALLENGE {i}/{len(target_challenges)}: {ch_title}")
        print(f"    URL: {ch_url}")
        print(f"    ID:  {ch_id}")

        # 1. Fetch full detail text
        print("    Fetching full page text with Playwright...")
        try:
            full_text = scrape_challenge_detail(ch_url)
        except Exception as e:
            logger.error("Failed to scrape detail page for %s: %s", ch_url, e)
            has_errors = True
            continue

        if not full_text:
            logger.warning("Empty detail text returned for %s. Skipping.", ch_url)
            has_errors = True
            continue

        print(f"    Retrieved {len(full_text)} characters of detail content.")

        # 2. Extract structured details with Gemini
        print("    Extracting structured metadata with Gemini...")
        extracted_data = None
        try:
            extracted_data = extract_challenge_details(
                full_text=full_text,
                title=ch_title,
                url=ch_url,
            )
        except Exception as e:
            logger.error("Gemini extraction error on %s: %s", ch_title, e)
            has_errors = True

        if not extracted_data:
            logger.warning("No structured data returned from Gemini for %s.", ch_title)
            has_errors = True
            continue

        print("    [Metadata extracted successfully]")
        if is_jacket_challenge(extracted_data):
            print("    [!] 🧥 PRIZE ALERT: AWS BUILDER JACKET DETECTED IN THIS CHALLENGE!")

        # 3. Generate implementation plan with Gemini
        print("    Generating implementation plan with Gemini...")
        plan_data = None
        try:
            plan_data = generate_implementation_plan(extracted_data)
        except Exception as e:
            logger.error("Gemini planner error on %s: %s", ch_title, e)
            has_errors = True

        if not plan_data:
            logger.warning("No implementation plan returned from Gemini for %s.", ch_title)
            has_errors = True
            continue

        print(f"    [Implementation plan generated successfully - Est: {plan_data.get('time_estimate', 'N/A')}]")

        # 4. Dispatch email notification via Gmail API
        email_ok = True
        if not args.no_email and recipient_email:
            print(f"    Sending alert email to {recipient_email} via Gmail API...")
            try:
                msg_resp = send_challenge_email(
                    challenge_json=extracted_data,
                    plan_json=plan_data,
                    to_email=recipient_email,
                    challenge_url=ch_url,
                )
                print(f"    [Email delivered! Message ID: {msg_resp.get('id')}]")
                email_ok = True
            except GmailAuthExpiredError as e:
                logger.critical("FATAL AUTH ERROR: %s", e)
                print(f"\n    [CRITICAL AUTH FAILURE] {e}")
                print("    Aborting pipeline immediately to prevent burning API calls on undeliverable challenges.\n")
                return 1
            except Exception as e:
                logger.error("Failed to send email alert for %s: %s", ch_title, e)
                email_ok = False
                has_errors = True
        elif args.no_email:
            print("    [--no-email flag active - email dispatch skipped]")
            email_ok = True
        else:
            print("    [No recipient email configured - email dispatch skipped]")
            email_ok = True

        # 5. Persist state (only if email was successful or intentionally skipped)
        if not args.dry_run and email_ok:
            try:
                save_seen_challenge(
                    challenge_id=ch_id,
                    title=ch_title,
                    date_detected=now,
                )
                print(f"    [Recorded {ch_id} to seen_challenges.json]")
            except Exception as e:
                logger.error("Failed to persist seen challenge %s: %s", ch_id, e)
                has_errors = True
        elif not email_ok:
            print(f"    [WARNING] Email failed - {ch_id} will be retried on next run")

        processed_count += 1

    print()
    print("=" * 65)
    if has_errors:
        print(f"  Pipeline finished with warnings/errors ({processed_count}/{len(target_challenges)} processed).")
        print("=" * 65)
        return 1
    else:
        print(f"  Pipeline successfully completed all {processed_count} challenge(s).")
        print("=" * 65)
        return 0


def main() -> None:
    exit_code = run_pipeline()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
