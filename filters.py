"""
Challenge Filters (Part 2 of 7)
================================
Determines which scraped items are "actionable" challenges vs. regular
content. This is the first layer applied before change detection.

Currently: only weekend challenges pass the filter.
To widen later: add keywords to ACTIONABLE_KEYWORDS below.
"""

import logging

logger = logging.getLogger("aws_scraper")

# ---------------------------------------------------------------------------
# Editable keyword list — add terms here to widen the filter
# ---------------------------------------------------------------------------
# Each keyword is checked case-insensitively against the item's title.
# An item passes if its title contains ANY of these phrases.
ACTIONABLE_KEYWORDS = [
    "weekend challenge",
]


def is_actionable_challenge(item: dict) -> bool:
    """
    Return True if the scraped item represents an actionable challenge
    (one we want to track, notify about, and analyze).

    Currently matches items whose title contains any phrase in
    ACTIONABLE_KEYWORDS (case-insensitive).

    Args:
        item: A dict from scrape_challenge_listing() with at least a
              'title' key.

    Returns:
        True if the item is an actionable challenge, False otherwise.
    """
    title = (item.get("title") or "").lower()
    return any(keyword in title for keyword in ACTIONABLE_KEYWORDS)
