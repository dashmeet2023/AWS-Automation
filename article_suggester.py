"""
Option 2: Bio-Based Interest Matcher & Daily Article Suggester
===============================================================
Matches community articles against your profile bio interests and sends
the Top 2-3 tailored recommendations to WhatsApp for quick commenting.
"""

import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

from dotenv import load_dotenv
from google import genai
from google.genai import types

from scraper import scrape_challenge_listing
from whatsapp_notifier import send_whatsapp_text, clean_value

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")
logger = logging.getLogger("aws_scraper")

USER_BIO_INTERESTS = [
    "Serverless",
    "EventBridge & Lambda",
    "Cloud Architecture & System Design",
    "Python & AWS SDK",
    "Generative AI & LLMs"
]

def generate_article_suggestions() -> List[Dict[str, Any]]:
    """Scrapes community articles and uses Gemini AI to select Top 2-3 matching user interests."""
    print("=== OPTION 2: BIO-BASED ARTICLE SUGGESTER ===")
    
    print("[SUGGESTER] Scraping community articles from builder.aws.com...")
    all_articles = scrape_challenge_listing()
    
    if not all_articles:
        print("[SUGGESTER] No articles scraped. Using fallback curated list.")
        all_articles = [
            {"title": "Building Resilient Event-Driven Microservices with AWS EventBridge", "url": "https://builder.aws.com/content/eventbridge-microservices"},
            {"title": "Optimizing AWS Lambda Performance & Cold Starts in 2026", "url": "https://builder.aws.com/content/lambda-optimization"},
            {"title": "Deploying Gemini & Bedrock AI Agents on AWS Cloud", "url": "https://builder.aws.com/content/ai-agents-aws"}
        ]
        
    print(f"[SUGGESTER] Analyzing {len(all_articles)} articles against bio interests: {USER_BIO_INTERESTS}...")
    
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Warning: GEMINI_API_KEY missing. Returning top 3 scraped articles.")
        return all_articles[:3]
        
    client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    
    prompt = f"""You are a personal technical curator.
USER BIO INTERESTS: {json.dumps(USER_BIO_INTERESTS)}

CANDIDATE ARTICLES:
{json.dumps(all_articles[:15], indent=2)}

Select the top 2-3 articles that BEST match the user's bio interests.
Return a valid JSON list of objects:
[
  {{
    "title": "Article Title",
    "url": "Article URL",
    "matched_interest": "Why this matches the user's bio"
  }}
]

Respond ONLY with valid JSON. Do not include markdown code fence block formatting."""

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.2)
        )
        
        clean_resp = response.text.strip()
        if clean_resp.startswith("```"):
            clean_resp = clean_resp.split("```")[1]
            if clean_resp.startswith("json"):
                clean_resp = clean_resp[4:]
        clean_resp = clean_resp.strip()
        
        suggestions = json.loads(clean_resp)
        print(f"[SUGGESTER] Selected {len(suggestions)} top article matches!")
        return suggestions
    except Exception as e:
        print(f"Warning calling Gemini for suggestions: {e}")
        return all_articles[:3]

def send_daily_suggestions_whatsapp():
    """Formats and dispatches the daily WhatsApp recommendation poll."""
    suggestions = generate_article_suggestions()
    
    suggestions_text_list = []
    for i, item in enumerate(suggestions, 1):
        t = item.get("title", "AWS Article")
        u = item.get("url", "https://builder.aws.com")
        m = item.get("matched_interest", "AWS Cloud")
        suggestions_text_list.append(f"{i}. *{t}*\n   🎯 Match: _{m}_\n   🔗 {u}")
        
    suggestions_str = "\n\n".join(suggestions_text_list)
    
    wa_msg = f"""🎯 *AWS Builder AI Suggestions For You Today*
_(Matched to your bio: Serverless, Cloud Architecture, AI)_

{suggestions_str}

💬 *What would you like to do today?*
- Reply *1* or *2* with your comment text to post a comment!
- Send a *PDF file* to auto-publish a new article!
- Reply *NO* to skip today."""

    print("\n[WHATSAPP DISPATCH] Sending daily article recommendations to WhatsApp...")
    target_number = os.getenv("WHATSAPP_RECIPIENT_NUMBER", "")
    send_whatsapp_text(target_number, wa_msg)

if __name__ == "__main__":
    send_daily_suggestions_whatsapp()
