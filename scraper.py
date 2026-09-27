"""
AWS Builder Center Challenge Scraper (Part 1 of 7)
====================================================
Scrapes challenges/content from the AWS Builder Center (builder.aws.com).

WHY PLAYWRIGHT?
    The Builder Center is a React SPA — every page returns an empty
    <div id="root"> shell when fetched with plain HTTP requests.
    Playwright drives a real Chromium browser to render the JS content.

USAGE:
    pip install -r requirements.txt
    playwright install chromium
    python scraper.py

ARCHITECTURE (for future parts):
    Part 1: This scraper (current)
    Part 2: Change detection
    Part 3: AI analysis
    Part 4: Email notifications
    Parts 5-7: Database, scheduling, dashboard
"""

import hashlib
import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from typing import Optional

from playwright.sync_api import (
    sync_playwright,
    Page,
    Browser,
    TimeoutError as PlaywrightTimeoutError,
)

# ---------------------------------------------------------------------------
# Configuration — adjust these if the Builder Center changes its URL structure
# ---------------------------------------------------------------------------
BASE_URL = "https://builder.aws.com"

# Pages to scan for challenge/content listings:
#   - Homepage: features recent community articles (social feed)
#   - Hackathons: structured hackathon/challenge cards with dates & descriptions
LISTING_PAGES = [
    f"{BASE_URL}",                    # Homepage — recent articles in feed
    f"{BASE_URL}/build/hackathons",   # Hackathons — the actual challenge cards
]

# URL patterns that represent REAL content we want to capture.
# Other links (profiles, topic tags, nav, polls, comment anchors) are excluded.
CONTENT_URL_PATTERNS = [
    "/content/",          # Articles and challenge write-ups
    "/build/hackathons/", # Hackathon detail pages (e.g., Zero to Shipped)
]

# URL patterns to EXCLUDE even if they pass other filters
EXCLUDE_URL_PATTERNS = [
    "#comments",          # Comment section anchors (duplicate of the article)
    "/community/@",       # Author profile links
    "/learn/topics/",     # Topic tag links
    "/poll/",             # Community polls (not challenges)
    "/connect/space",     # Community spaces
    "/connect/spaces",    # Spaces listing
    "/build/workshops",   # Workshop catalog (separate from challenges)
    "/wishlist",          # Feature wishlist
    "/topics",            # Topics index
    "?tab=",              # Tab variations of pages already captured
]

# Directory for debug artifacts (screenshots)
DEBUG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug")

# Playwright settings
HEADLESS = True                   # Set False for debugging (shows the browser)
WAIT_TIMEOUT_MS = 20_000          # Max ms to wait for page elements to appear
NAVIGATION_TIMEOUT_MS = 30_000    # Max ms to wait for page navigation
VIEWPORT = {"width": 1280, "height": 900}

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("aws_scraper")


# ---------------------------------------------------------------------------
# Helper: generate a stable challenge ID
# ---------------------------------------------------------------------------
def _make_challenge_id(url: str) -> str:
    """
    Generate a stable, unique ID for a challenge/content item.

    Strategy:
    1. If the URL contains a Builder Center content ID (e.g., /content/{id}/slug),
       use that — it's assigned by AWS and is perfectly stable.
    2. If the URL contains a hackathon UUID, use that.
    3. Otherwise, fall back to a SHA-256 hash of the URL.
    """
    # Content articles: /content/{cosmic-id}/{slug}
    match = re.search(r"/content/([A-Za-z0-9]+)/", url)
    if match:
        return f"content-{match.group(1)}"

    # Hackathons: /build/hackathons/{uuid}/{slug}
    match = re.search(
        r"/build/hackathons/([0-9a-f-]{36})/", url
    )
    if match:
        return f"hackathon-{match.group(1)}"

    # Fallback: hash the URL
    return f"hash-{hashlib.sha256(url.encode()).hexdigest()[:16]}"


def _is_content_url(href: str) -> bool:
    """Check if a URL matches our content patterns and doesn't match exclusions."""
    # Must match at least one content pattern
    if not any(pat in href for pat in CONTENT_URL_PATTERNS):
        return False
    # Must NOT match any exclusion pattern
    if any(pat in href for pat in EXCLUDE_URL_PATTERNS):
        return False
    return True


def _save_debug_screenshot(page: Page, name: str) -> None:
    """Save a screenshot for debugging."""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        path = os.path.join(DEBUG_DIR, f"{name}.png")
        page.screenshot(path=path, full_page=True)
        logger.info("Debug screenshot saved: %s", path)
    except Exception as e:
        logger.debug("Could not save debug screenshot: %s", e)


def _save_debug_html(page: Page, name: str) -> None:
    """Save the full rendered page HTML for debugging DOM structure."""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        path = os.path.join(DEBUG_DIR, f"{name}.html")
        html_content = page.content()
        with open(path, "w", encoding="utf-8") as f:
            f.write(html_content)
        logger.info("Debug HTML saved: %s (%d bytes)", path, len(html_content))
    except Exception as e:
        logger.debug("Could not save debug HTML: %s", e)


# ---------------------------------------------------------------------------
# Core scraper: extract content items from a single rendered page
# ---------------------------------------------------------------------------
def _extract_content_from_page(page: Page, page_url: str) -> list[dict]:
    """
    Extract content/challenge cards from a fully rendered page.

    Uses JavaScript to walk the DOM, excluding nav/header/footer elements.
    Only keeps links matching CONTENT_URL_PATTERNS (articles, hackathons).

    Returns a list of dicts with challenge data.
    """
    # Use JS to pull all <a> elements with their surrounding card context,
    # then filter in Python where we have cleaner pattern matching.
    raw_items = page.evaluate("""() => {
        const results = [];
        const allLinks = document.querySelectorAll('a[href]');

        for (const link of allLinks) {
            const href = link.getAttribute('href') || '';
            if (!href || href === '/' || href === '#') continue;

            // Skip links inside nav/header/footer
            if (link.closest(
                'nav, header, footer, [role="navigation"], [role="banner"], ' +
                '[role="contentinfo"]'
            )) continue;

            // Walk up at most 3 levels to find a card container.
            // Limiting depth prevents us from reaching the page hero section.
            let container = link;
            for (let i = 0; i < 3; i++) {
                if (!container.parentElement) break;
                container = container.parentElement;
                const cls = container.className || '';
                const role = container.getAttribute('role') || '';
                if (cls.match(/card|Card|item|Item|tile|Tile/i) ||
                    role === 'listitem' || role === 'article') {
                    break;
                }
            }

            // Title extraction strategy — prefer the closest heading to the link:
            // 1. Try heading inside the link itself
            // 2. Try heading inside the container
            // 3. Try the link's visible text
            let title = '';
            const linkHeading = link.querySelector('h1, h2, h3, h4');
            if (linkHeading) {
                title = linkHeading.innerText?.trim() || '';
            }
            if (!title) {
                const containerHeading = container.querySelector('h1, h2, h3, h4');
                if (containerHeading) {
                    title = containerHeading.innerText?.trim() || '';
                }
            }
            if (!title) {
                title = link.innerText?.trim() || '';
                // Truncate excessively long link text (probably grabbed too much)
                if (title.length > 200) title = title.substring(0, 200);
            }

            // Description — look for <p> or description-class elements
            // but NOT from the link itself (to avoid duplicating title text)
            let description = '';
            const descEl = container.querySelector(
                'p:not(a p), [class*="description"], [class*="Description"], ' +
                '[class*="subtitle"], [class*="summary"]'
            );
            if (descEl) {
                const t = descEl.innerText?.trim() || '';
                if (t && t !== title && t.length < 500) description = t;
            }

            // Date/deadline — prefer datetime attribute for machine-readable dates
            let deadline = '';
            const dateEl = container.querySelector(
                'time, [class*="deadline"], [class*="Deadline"]'
            );
            if (dateEl) {
                deadline = (dateEl.getAttribute('datetime') ||
                            dateEl.innerText || '').trim();
            }

            results.push({
                href: href,
                title: title,
                description: description || null,
                deadline: deadline || null,
            });
        }
        return results;
    }""")

    logger.info(
        "DOM scan found %d total links on %s", len(raw_items), page_url
    )

    # --- Known bogus values to filter out ---
    # The hero banner text that gets picked up when container walk overshoots
    BOGUS_TITLES = {"if \nbuilding: \nstart_here()", "if\nbuilding:\nstart_here()"}
    # The site-wide meta description, not a real article description
    SITE_META_DESC = "join a community of builders"

    # Filter to only real content URLs and de-duplicate
    challenges = []
    seen_urls = set()

    for item in raw_items:
        href = item["href"]

        # Normalize to full URL
        if href.startswith("/"):
            full_url = f"{BASE_URL}{href}"
        elif href.startswith("http"):
            full_url = href
        else:
            continue

        # Apply content URL filtering
        if not _is_content_url(full_url):
            continue

        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)

        # --- Post-process title ---
        title = item["title"]
        # Derive a clean title from the URL slug for validation/fallback
        slug = full_url.rstrip("/").split("/")[-1]
        slug_title = slug.replace("-", " ").replace("_", " ").title()
        slug_words = set(slug.lower().replace("-", " ").split())

        # Detect bogus titles:
        # 1. Known hero banner text or newlines
        # 2. Title that shares zero words with the URL slug (wrong heading bled in)
        is_bogus_title = (
            not title
            or title in BOGUS_TITLES
            or "\n" in title
            or len(title.split()) < 2
        )

        if not is_bogus_title and slug_words:
            # Check if the extracted title has ANY word overlap with the URL slug.
            # If zero overlap, the title was extracted from a neighboring card's
            # heading (common in carousel/spotlight sections).
            title_words = set(title.lower().split())
            # Remove common English stop words AND site-specific words that
            # appear on nearly every AWS URL (provide zero disambiguation)
            stop_words = {"a", "an", "the", "and", "or", "of", "to", "in",
                          "on", "for", "with", "is", "at", "by", "from", "how",
                          "your", "you", "what", "when", "why", "its", "it",
                          # AWS-site-specific: these appear in most URLs/titles
                          "aws", "amazon", "builder", "center", "community"}
            meaningful_overlap = (title_words - stop_words) & (slug_words - stop_words)
            if not meaningful_overlap:
                is_bogus_title = True

        if is_bogus_title:
            title = slug_title

        # --- Post-process description ---
        desc = item["description"]
        if desc and SITE_META_DESC in desc.lower():
            desc = None  # Discard site-wide boilerplate
        # Truncate extremely long descriptions (like full hackathon rules)
        if desc and len(desc) > 300:
            desc = desc[:297] + "..."

        # --- Post-process deadline ---
        deadline = item["deadline"]
        # Discard timestamps that look like article publish dates (past dates),
        # keep only future-looking dates or human-readable deadline text
        if deadline and "ago" in deadline.lower():
            deadline = None  # "19h ago" is a publish timestamp, not a deadline

        challenges.append({
            "challenge_id": _make_challenge_id(full_url),
            "title": title,
            "url": full_url,
            "deadline": deadline,
            "short_description": desc,
        })

    logger.info(
        "After filtering: %d content items from %s",
        len(challenges), page_url,
    )
    return challenges


# ---------------------------------------------------------------------------
# Core scraper: challenge listing (scans multiple pages)
# ---------------------------------------------------------------------------
def scrape_challenge_listing(
    browser: Optional[Browser] = None,
) -> list[dict]:
    """
    Scan the Builder Center pages and extract all visible content/challenge
    items.

    Returns a list of dicts, each with keys:
        - challenge_id      (str)       stable unique identifier
        - title             (str)       challenge/article title
        - url               (str)       direct link to the detail page
        - deadline          (str|None)  deadline if visible
        - short_description (str|None)  brief description if visible

    If no challenges are found or pages fail to load, returns an empty
    list and logs a warning (never raises).
    """
    owns_browser = browser is None
    all_challenges: list[dict] = []
    seen_urls: set[str] = set()

    try:
        pw = None
        if owns_browser:
            pw = sync_playwright().start()
            browser = pw.chromium.launch(headless=HEADLESS)

        page: Page = browser.new_page(viewport=VIEWPORT)
        page.set_default_timeout(WAIT_TIMEOUT_MS)
        page.set_default_navigation_timeout(NAVIGATION_TIMEOUT_MS)

        # Capture browser console messages for CI logs
        console_errors: list[str] = []

        def _on_console(msg):
            level = msg.type  # "log", "warning", "error", etc.
            if level == "error":
                text = msg.text
                console_errors.append(text)
                logger.error("[BROWSER CONSOLE ERROR] %s", text)
            elif level == "warning":
                logger.warning("[BROWSER CONSOLE WARN] %s", msg.text)

        page.on("console", _on_console)

        for listing_url in LISTING_PAGES:
            try:
                logger.info("Navigating to %s", listing_url)
                response = page.goto(listing_url, wait_until="domcontentloaded")

                # Log HTTP response status
                if response:
                    status = response.status
                    logger.info(
                        "HTTP response status for %s: %d", listing_url, status
                    )
                    if status != 200:
                        logger.error(
                            "Non-200 status (%d) from %s — page may be blocked or down.",
                            status, listing_url,
                        )
                else:
                    logger.warning("No HTTP response received for %s", listing_url)

                # Wait for React to render content
                logger.info("Waiting for content to render...")
                try:
                    page.wait_for_selector(
                        "main, h1, h2, h3, [class*='card'], [class*='Card']",
                        timeout=10000,
                    )
                except PlaywrightTimeoutError:
                    logger.warning(
                        "Content didn't render on %s within timeout.",
                        listing_url,
                    )

                # Save debug screenshot
                slug = (
                    listing_url.replace(BASE_URL, "").replace("/", "_")
                    or "home"
                )
                _save_debug_screenshot(page, f"listing_{slug}")

                # Extract content items
                page_items = _extract_content_from_page(page, listing_url)

                # If this page yielded 0 items, dump the full HTML for diagnosis
                if not page_items:
                    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                    _save_debug_html(page, f"failed_scrape_{slug}_{ts}")
                    logger.warning(
                        "0 items extracted from %s — HTML dump saved for diagnosis.",
                        listing_url,
                    )

                # De-dup across pages
                for item in page_items:
                    if item["url"] not in seen_urls:
                        seen_urls.add(item["url"])
                        all_challenges.append(item)

                logger.info(
                    "Page %s: %d new items (total: %d)",
                    listing_url, len(page_items), len(all_challenges),
                )

            except PlaywrightTimeoutError:
                logger.error("Timeout on %s. Skipping.", listing_url)
            except Exception as e:
                logger.error("Error on %s: %s. Skipping.", listing_url, e)

        # Log summary of console errors
        if console_errors:
            logger.warning(
                "Browser emitted %d console error(s) during scraping. "
                "Review messages above for potential JS or API failures.",
                len(console_errors),
            )

        page.close()

        if not all_challenges:
            logger.warning(
                "No content items found across any page. The site may "
                "have changed, require login, or have no active content."
            )

    except Exception as e:
        logger.error("Unexpected error in scrape_challenge_listing: %s", e)
    finally:
        if owns_browser and browser:
            try:
                browser.close()
            except Exception:
                pass
            if pw:
                try:
                    pw.stop()
                except Exception:
                    pass

    return all_challenges


# ---------------------------------------------------------------------------
# Core scraper: individual challenge/article full text
# ---------------------------------------------------------------------------
def scrape_challenge_detail(
    url: str,
    browser: Optional[Browser] = None,
) -> Optional[str]:
    """
    Visit an individual challenge/content page and extract ALL visible text,
    stripped of navigation, footer, sidebar, and ads.

    This returns raw text (not parsed structure) — it will later be fed
    to an AI model for analysis in Part 3.

    Args:
        url:     Full URL of the challenge/article detail page.
        browser: Optional reusable Playwright Browser instance.

    Returns:
        The full visible text content as a string, or None on failure.
    """
    owns_browser = browser is None

    try:
        pw = None
        if owns_browser:
            pw = sync_playwright().start()
            browser = pw.chromium.launch(headless=HEADLESS)

        page: Page = browser.new_page(viewport=VIEWPORT)
        page.set_default_timeout(WAIT_TIMEOUT_MS)
        page.set_default_navigation_timeout(NAVIGATION_TIMEOUT_MS)

        logger.info("Fetching detail: %s", url)
        page.goto(url, wait_until="domcontentloaded")

        # Try progressively broader content selectors
        content_selectors = [
            "main",
            "article",
            '[role="main"]',
            '[class*="content-body"]',
            '[class*="ContentBody"]',
        ]

        content_text = None
        for selector in content_selectors:
            try:
                page.wait_for_selector(selector, timeout=8000)
                element = page.query_selector(selector)
                if element:
                    raw = element.inner_text() or ""
                    cleaned = re.sub(r"\n{3,}", "\n\n", raw).strip()
                    if len(cleaned) > 50:
                        content_text = cleaned
                        logger.info(
                            "Extracted %d chars via <%s>.", len(cleaned), selector
                        )
                        break
            except PlaywrightTimeoutError:
                continue

        if not content_text:
            # Fallback: strip noise elements, then grab body text
            logger.warning("No <main>/<article> found. Using body fallback.")
            page.evaluate("""() => {
                ['nav','header','footer','[role="navigation"]',
                 '[role="banner"]','[role="contentinfo"]',
                 '[class*="sidebar"]','[class*="Sidebar"]',
                 '[class*="footer"]','[class*="Footer"]',
                 '[class*="cookie"]','[class*="Cookie"]'
                ].forEach(sel => {
                    document.querySelectorAll(sel).forEach(el => el.remove());
                });
            }""")
            body = page.query_selector("body")
            if body:
                raw = body.inner_text() or ""
                cleaned = re.sub(r"\n{3,}", "\n\n", raw).strip()
                if len(cleaned) > 20:
                    content_text = cleaned
                    logger.info("Extracted %d chars from body.", len(cleaned))

        if not content_text:
            logger.warning("No text extracted from %s", url)

        page.close()
        return content_text

    except PlaywrightTimeoutError:
        logger.error("Timeout on detail page: %s", url)
        return None
    except Exception as e:
        logger.error("Error on detail page %s: %s", url, e)
        return None
    finally:
        if owns_browser and browser:
            try:
                browser.close()
            except Exception:
                pass
            if pw:
                try:
                    pw.stop()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# Convenience: run both scraping steps with a shared browser
# ---------------------------------------------------------------------------
def run_full_scrape() -> tuple[list[dict], Optional[str]]:
    """
    Run the full scraping pipeline:
    1. Scrape the challenge/content listing pages
    2. If items found, scrape the first one's detail page as a sample

    Returns:
        (challenges_list, sample_full_text)
    """
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=HEADLESS)
    sample_text = None

    try:
        challenges = scrape_challenge_listing(browser=browser)

        if challenges:
            first_url = challenges[0]["url"]
            logger.info("Sampling detail page: %s", first_url)
            sample_text = scrape_challenge_detail(first_url, browser=browser)
        else:
            logger.info("No items found. Skipping detail scrape.")

        return challenges, sample_text

    finally:
        browser.close()
        pw.stop()


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Force UTF-8 output on Windows to avoid cp1252 encoding errors
    import io
    sys.stdout = io.TextIOWrapper(
        sys.stdout.buffer, encoding="utf-8", errors="replace"
    )

    print("=" * 70)
    print("  AWS Builder Center -- Challenge Scraper (Part 1)")
    print("=" * 70)
    print()

    challenges, sample_text = run_full_scrape()

    # --- Pretty-print the challenge listing ---
    print("\n" + "-" * 70)
    print(f"  CONTENT/CHALLENGE LISTING  ({len(challenges)} items)")
    print("-" * 70)

    if not challenges:
        print(
            "  [!] No items found. The page may be empty, may have\n"
            "      changed layout, or may require authentication.\n"
            "      Check the log output above for details."
        )
    else:
        print(json.dumps(challenges, indent=2, ensure_ascii=False))

    # --- Pretty-print the sample full text ---
    print("\n" + "-" * 70)
    print("  SAMPLE FULL TEXT EXTRACTION")
    print("-" * 70)

    if sample_text:
        preview = sample_text[:2000]
        if len(sample_text) > 2000:
            preview += f"\n\n... [truncated -- {len(sample_text)} total chars]"
        print(preview)
    elif challenges:
        print("  [!] Could not extract full text from the first item.")
    else:
        print("  (skipped -- no items to extract)")

    print("\n" + "=" * 70)
    print("  Scraping complete. Ready for Part 2 (change detection).")
    print("=" * 70)
