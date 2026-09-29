"""
Option 1: PDF-to-Article Auto-Publisher
==========================================
Extracts text from PDF documents, uses Gemini 3.5 Flash Lite to convert them into
professionally formatted AWS Builder Markdown articles, fills real DOM fields on
builder.aws.com, clicks real Publish buttons, and verifies live publication URL.
"""

import base64
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pypdf import PdfReader
from playwright.sync_api import sync_playwright

from whatsapp_notifier import send_whatsapp_text, clean_value

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")
logger = logging.getLogger("aws_scraper")

STATE_FILE = "builder_session.json"
BASE_URL = "https://builder.aws.com"
WEEKLY_STATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weekly_stats.json")

class PublishError(Exception):
    """Raised when article publication fails due to auth or DOM errors."""
    pass

def extract_pdf_text(pdf_path: str) -> str:
    """Extract raw text from a PDF file using pypdf."""
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found at: {pdf_path}")
    
    print(f"[PDF EXTRACTOR] Extracting text from: {pdf_path}...")
    reader = PdfReader(pdf_path)
    text_runs = []
    for i, page in enumerate(reader.pages):
        t = page.extract_text()
        if t:
            text_runs.append(f"--- Page {i+1} ---\n{t}")
            
    full_text = "\n\n".join(text_runs).strip()
    print(f"[PDF EXTRACTOR] Extracted {len(full_text)} characters from {len(reader.pages)} page(s).")
    return full_text

def format_article_with_gemini(raw_text: str, custom_title: Optional[str] = None) -> Dict[str, Any]:
    """Uses Gemini 3.5 Flash Lite to convert raw PDF text into a polished AWS Builder Center article JSON."""
    print("[AI FORMATTER] Formatting PDF text into AWS Builder Article via Gemini...")
    
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is missing.")
        
    client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    
    prompt = f"""You are an expert technical editor converting a raw document into a publication-ready article for the AWS Builder Center developer platform.

RAW DOCUMENT TEXT:
\"\"\"
{raw_text[:12000]}
\"\"\"

{'CUSTOM TITLE REQUESTED: ' + custom_title if custom_title else ''}

Return a valid JSON object with the following schema:
{{
  "title": "A catchy, clear technical title for AWS developers",
  "summary": "A 2-sentence engaging summary",
  "tags": ["Tag1", "Tag2", "Tag3"],
  "content_markdown": "Full article body in clean Github-flavored Markdown with clear headings, code blocks, and lists."
}}

Respond ONLY with valid raw JSON. Do not include markdown code fence formatting like ```json."""

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.3,
            max_output_tokens=3000,
        )
    )

    clean_resp = response.text.strip()
    if clean_resp.startswith("```"):
        clean_resp = clean_resp.split("```")[1]
        if clean_resp.startswith("json"):
            clean_resp = clean_resp[4:]
    clean_resp = clean_resp.strip()
    
    article_data = json.loads(clean_resp)
    print(f"[AI FORMATTER] Article Generated: '{article_data.get('title')}' (Tags: {article_data.get('tags')})")
    return article_data

def increment_weekly_articles_count() -> None:
    """Increments articles_published count in weekly_stats.json on verified publication."""
    stats = {}
    if os.path.exists(WEEKLY_STATS_FILE):
        try:
            with open(WEEKLY_STATS_FILE, "r", encoding="utf-8") as f:
                stats = json.load(f)
        except Exception:
            pass

    current = stats.get("articles_published", 0)
    stats["articles_published"] = current + 1
    
    try:
        with open(WEEKLY_STATS_FILE, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)
        print(f"[STATS UPDATED] Incremented weekly articles_published to {stats['articles_published']}")
    except Exception as e:
        logger.error("Error updating weekly_stats.json: %s", e)

def publish_article_to_builder(article_data: Dict[str, Any], preview_only: bool = False) -> str:
    """
    Publishes the article to builder.aws.com using Playwright.
    Raises PublishError if authentication or submission fails.
    """
    print("[PUBLISHER] Launching Playwright for real article publication...")
    
    if not os.path.exists(STATE_FILE):
        raise PublishError("builder_session.json missing. Cannot publish article.")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        
        try:
            context = browser.new_context(storage_state=STATE_FILE, viewport={"width": 1400, "height": 900})
        except Exception as e:
            browser.close()
            raise PublishError(f"Failed to load storage state {STATE_FILE}: {e}")
            
        page = context.new_page()
        
        # 1. Navigation & Auth Check
        print("[PUBLISHER] Navigating to builder.aws.com...")
        page.goto(BASE_URL, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(3000)
        
        signin_count = page.locator("button[aria-label='Sign in'], a[aria-label='Sign in'], button:has-text('Sign in')").count()
        if signin_count > 0:
            browser.close()
            raise PublishError("User session is unauthenticated ('Sign in' button present). Please re-authenticate builder_session.json.")

        # 2. Locate Create Article Button / Page
        print("[PUBLISHER] Locating Create Article editor interface...")
        create_btn = page.locator("a[aria-label='Create'], a[href*='/create'], a[href*='/new'], button:has-text('Create')").first
        
        if create_btn.count() > 0:
            create_btn.click()
            page.wait_for_timeout(4000)
        else:
            # Try direct URL navigation
            page.goto(f"{BASE_URL}/content/new", wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(3000)
            
        # 3. Locate & Fill Form Fields
        title_input = page.locator("input[name='title'], input[placeholder*='Title'], input[aria-label*='Title']").first
        content_editor = page.locator("textarea[name='content'], [contenteditable='true'], textarea[placeholder*='content'], textarea").first
        tags_input = page.locator("input[name='tags'], input[placeholder*='Tag'], input[placeholder*='tag']").first
        publish_submit_btn = page.locator("button:has-text('Publish'), button:has-text('Submit'), button[type='submit']").first

        if title_input.count() == 0 or content_editor.count() == 0:
            # Save debug screenshot for DOM inspection
            debug_shot = os.path.join(os.path.dirname(STATE_FILE), "publish_form_debug.png")
            page.screenshot(path=debug_shot)
            browser.close()
            raise PublishError(f"Create article form selectors not found on page (URL: {page.url}). Debug screenshot saved to {debug_shot}.")

        title_val = article_data.get("title", "New AWS Builder Article")
        content_val = article_data.get("content_markdown", "")
        tags_list = article_data.get("tags", ["AWS"])

        print(f"[PUBLISHER] Filling Title: '{title_val}'")
        title_input.fill(title_val)
        
        print(f"[PUBLISHER] Filling Content ({len(content_val)} chars)...")
        content_editor.fill(content_val)

        if tags_input.count() > 0:
            tags_str = ", ".join(tags_list)
            print(f"[PUBLISHER] Filling Tags: '{tags_str}'")
            tags_input.fill(tags_str)

        if preview_only:
            preview_shot = os.path.join(os.path.dirname(STATE_FILE), "article_preview.png")
            page.screenshot(path=preview_shot)
            print(f"[PREVIEW MODE] Form filled. Screenshot saved to {preview_shot}. Submission paused for user review.")
            browser.close()
            return f"PREVIEW_SAVED:{preview_shot}"

        # 4. Click Submit & Verify Real Publication
        if publish_submit_btn.count() == 0 or not publish_submit_btn.is_enabled():
            browser.close()
            raise PublishError("Publish submit button is missing or disabled.")

        print("[PUBLISHER] Submitting article to AWS Builder Center...")
        publish_submit_btn.click()
        page.wait_for_timeout(5000)

        # Verification check
        final_url = page.url
        if final_url == BASE_URL or "new" in final_url or "create" in final_url:
            # Check for error toasts or messages
            err_msg = page.locator("[class*='error'], [class*='alert']").inner_text() if page.locator("[class*='error']").count() > 0 else "URL did not change after submission"
            browser.close()
            raise PublishError(f"Article publication failed validation on page: {err_msg}")

        print(f"✅ [PUBLICATION VERIFIED] Article published live at URL: {final_url}")
        
        try:
            context.storage_state(path=STATE_FILE)
        except Exception:
            pass
            
        browser.close()
        return final_url

def process_pdf_and_publish(pdf_path: str, custom_title: Optional[str] = None, preview_only: bool = False) -> Dict[str, Any]:
    """Complete end-to-end pipeline: PDF -> AI Format -> Playwright Publish -> WhatsApp Notify."""
    print(f"=== OPTION 1: PDF-TO-ARTICLE AUTO-PUBLISHER ===")
    
    raw_text = extract_pdf_text(pdf_path)
    article_data = format_article_with_gemini(raw_text, custom_title)
    
    try:
        pub_url = publish_article_to_builder(article_data, preview_only=preview_only)
    except PublishError as err:
        print(f"❌ [PUBLISH FAILED] {err}")
        return {
            "status": "failed",
            "error": str(err),
            "article_data": article_data
        }
        
    if preview_only:
        return {
            "status": "preview",
            "preview_image": pub_url,
            "article_data": article_data
        }

    # Increment weekly stats only on 100% verified publication success
    increment_weekly_articles_count()

    title = article_data.get("title", "New AWS Builder Article")
    tags_str = ", ".join(article_data.get("tags", ["AWS", "Cloud"]))
    
    wa_msg = f"""📝 *AWS Builder Article Published!*

🎉 *Title*: {title}
🏷️ *Tags*: {tags_str}

🔗 *Live Article URL*: {pub_url}"""

    print("\n[WHATSAPP DISPATCH] Sending verified publication confirmation to WhatsApp...")
    target_number = os.getenv("WHATSAPP_RECIPIENT_NUMBER", "")
    send_whatsapp_text(target_number, wa_msg)
    
    return {
        "status": "success",
        "title": title,
        "url": pub_url,
        "article_data": article_data
    }

if __name__ == "__main__":
    if len(sys.argv) > 1:
        pdf_file = sys.argv[1]
        process_pdf_and_publish(pdf_file)
    else:
        print("Usage: python publish_article.py <path_to_pdf_file>")
