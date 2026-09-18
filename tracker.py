"""
Change Detection Tracker (Part 2 of 7)
=======================================
Tracks which challenges have already been seen so we only process new ones.
State is persisted in a human-readable JSON file (seen_challenges.json).

Flow:
    scraped items → is_actionable_challenge() filter → seen_ids filter → new items
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

from filters import is_actionable_challenge

logger = logging.getLogger("aws_scraper")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
# Path to persistent state files
SEEN_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "seen_challenges.json"
)
HEALTH_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "health.json"
)


# ---------------------------------------------------------------------------
# Load / save seen challenges
# ---------------------------------------------------------------------------
def load_seen_challenges(filepath: Optional[str] = None) -> set[str]:
    """
    Load the set of previously-seen challenge IDs from disk.

    If the file doesn't exist yet, creates it with an empty array and
    returns an empty set.

    Args:
        filepath: Override path for testing. Defaults to SEEN_FILE.

    Returns:
        A set of challenge_id strings that have been seen before.
    """
    path = filepath or SEEN_FILE

    if not os.path.exists(path):
        # First run — create the empty file
        with open(path, "w", encoding="utf-8") as f:
            json.dump([], f)
        logger.info("Created new seen-challenges file: %s", path)
        return set()

    try:
        with open(path, "r", encoding="utf-8") as f:
            records = json.load(f)
        if not isinstance(records, list):
            logger.warning("seen_challenges.json is not a list. Resetting.")
            return set()
        seen = {r["challenge_id"] for r in records if "challenge_id" in r}
        logger.info("Loaded %d seen challenge IDs from %s", len(seen), path)
        return seen
    except (json.JSONDecodeError, KeyError) as e:
        logger.error("Failed to parse %s: %s. Starting fresh.", path, e)
        return set()


def save_seen_challenge(
    challenge_id: str,
    title: str,
    date_detected: Optional[str] = None,
    filepath: Optional[str] = None,
) -> None:
    """
    Append a newly-seen challenge record to the JSON state file.

    The file is pretty-printed so humans can read/edit it directly.

    Args:
        challenge_id:  The stable challenge ID.
        title:         The challenge title (for human readability).
        date_detected: ISO 8601 timestamp. Defaults to now (UTC).
        filepath:      Override path for testing. Defaults to SEEN_FILE.
    """
    path = filepath or SEEN_FILE

    if date_detected is None:
        date_detected = datetime.now(timezone.utc).isoformat()

    # Load existing records (or start fresh)
    records = []
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                records = json.load(f)
            if not isinstance(records, list):
                records = []
        except (json.JSONDecodeError, IOError):
            records = []

    # Avoid recording duplicate IDs
    if any(r.get("challenge_id") == challenge_id for r in records):
        logger.info("Challenge %s already recorded in %s. Skipping duplicate.", challenge_id, path)
        return

    # Append the new record
    records.append({
        "challenge_id": challenge_id,
        "title": title,
        "date_detected": date_detected,
    })

    # Write back, pretty-printed
    with open(path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)

    logger.info("Saved new challenge: %s (%s)", title, challenge_id)


# ---------------------------------------------------------------------------
# Health state tracking
# ---------------------------------------------------------------------------
def load_health_state(filepath: Optional[str] = None) -> dict[str, Any]:
    """
    Load health state tracking consecutive zero scrapes and last success timestamp.
    Defaults to {"consecutive_zero_scrapes": 0, "last_success": None} if missing or invalid.
    """
    path = filepath or HEALTH_FILE
    if not os.path.exists(path):
        return {"consecutive_zero_scrapes": 0, "last_success": None}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return {
                    "consecutive_zero_scrapes": int(data.get("consecutive_zero_scrapes", 0)),
                    "last_success": data.get("last_success"),
                }
    except (json.JSONDecodeError, IOError) as e:
        logger.warning("Failed to parse health file %s: %s. Returning default.", path, e)
    return {"consecutive_zero_scrapes": 0, "last_success": None}


def save_health_state(state: dict[str, Any], filepath: Optional[str] = None) -> None:
    """Save health state to JSON file."""
    path = filepath or HEALTH_FILE
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    logger.info("Saved health state to %s: %s", path, state)


# ---------------------------------------------------------------------------
# Core: filter for new actionable challenges
# ---------------------------------------------------------------------------
def filter_new_challenges(
    scraped_items: list[dict],
    seen_ids: set[str],
) -> list[dict]:
    """
    Apply the two-stage filter to scraped items:
      1. is_actionable_challenge() — keeps only weekend challenges (etc.)
      2. seen_ids check — removes anything already tracked

    Args:
        scraped_items: Full list of dicts from scrape_challenge_listing().
        seen_ids:      Set of challenge_id strings already seen.

    Returns:
        List of dicts that are both actionable AND new (never seen before).
    """
    # Stage 1: keep only actionable challenges
    actionable = [
        item for item in scraped_items
        if is_actionable_challenge(item)
    ]
    logger.info(
        "Actionable filter: %d / %d items passed",
        len(actionable), len(scraped_items),
    )

    # Stage 2: remove already-seen items
    new_items = [
        item for item in actionable
        if item["challenge_id"] not in seen_ids
    ]
    logger.info(
        "New challenges: %d / %d actionable items are unseen",
        len(new_items), len(actionable),
    )

    return new_items
