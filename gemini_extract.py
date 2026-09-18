"""
Challenge AI Extraction (Part 3 of 7)
======================================
Extracts structured metadata (summary, requirements, prizes, swag, deadline)
from raw challenge text using the Google GenAI SDK and Gemini models.
"""

import json
import logging
import os
import re
from typing import Any, Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError

# Load .env file if present
load_dotenv()

logger = logging.getLogger("aws_scraper")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
# Confirmed free-tier models on Google AI Studio
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
FALLBACK_MODEL = "gemini-3.6-flash"

# ---------------------------------------------------------------------------
# Prompt Template
# ---------------------------------------------------------------------------
CHALLENGE_EXTRACTION_PROMPT_TEMPLATE = """You are an expert technical analyst analyzing an AWS developer challenge or hackathon.

Read the challenge document below carefully and extract structured information into JSON.

TITLE: {title}
SOURCE URL: {url}

CHALLENGE DOCUMENT TEXT:
\"\"\"
{full_text}
\"\"\"

CRITICAL EXTRACTION RULES (STRICT ANTI-HALLUCINATION):
1. 'prize': Extract the exact prize if explicitly stated (e.g. "$500 AWS credits", "$5,000 AWS credits"). If NO prize is explicitly stated in the text, you MUST return null. Never guess or invent a prize.
2. 'swag': Extract specific swag items if explicitly mentioned (e.g. "AWS branded t-shirt", "jacket, backpack, and keyboard"). If NO swag is explicitly mentioned in the text, you MUST return null. Never guess or invent swag.
3. 'deadline': Extract the submission deadline or duration timeframe if explicitly stated in the text. If NO deadline or timeframe is mentioned, you MUST return null.
4. 'technical_requirements': List specific tools, AWS services, programming languages, or technical requirements mentioned in the text. Return as an array of strings.
5. 'judging_criteria': List stated criteria for evaluation/judging. Return as an array of strings. If none are stated, return an empty array [].
6. 'difficulty_estimate': Must be exactly one of: "beginner", "intermediate", "advanced" based on the technical skills required.
7. 'brief_summary': A concise 2-3 sentence plain-English summary of what the challenge asks participants to build or do.
8. 'challenge_title': The official challenge title.

Return ONLY valid JSON matching this exact structure:
{{
  "challenge_title": "string",
  "brief_summary": "string",
  "deadline": "string or null",
  "prize": "string or null",
  "swag": "string or null",
  "technical_requirements": ["string"],
  "judging_criteria": ["string"],
  "difficulty_estimate": "beginner" | "intermediate" | "advanced"
}}
"""

STRICT_JSON_RETRY_PROMPT = """Your previous response could not be parsed as valid JSON.
Please re-output the extraction for the challenge as ONLY raw valid JSON with no markdown formatting, no code fences (do not wrap with ```json), and no introductory or explanatory text.
"""


def _get_genai_client() -> genai.Client:
    """
    Initialize and return a google-genai Client using GEMINI_API_KEY from env.
    Never logs or prints the key.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set. Please add GEMINI_API_KEY to your local .env file."
        )
    return genai.Client(api_key=api_key)


def _clean_json_text(text: str) -> str:
    """Strip code fences, whitespace, or preamble from model output if present."""
    text = text.strip()
    # Remove markdown code fences ```json ... ``` or ``` ... ```
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def extract_challenge_details(
    full_text: str,
    title: str,
    url: str,
    model: str = DEFAULT_MODEL,
) -> Optional[dict[str, Any]]:
    """
    Analyze challenge text using Gemini and return structured metadata.

    Args:
        full_text: Raw text content from scrape_challenge_detail().
        title: Title of the challenge.
        url: Direct link to the challenge page.
        model: Gemini model identifier to use.

    Returns:
        Parsed dict containing structured fields, or None if extraction fails.
    """
    if not full_text or not full_text.strip():
        logger.warning("Empty full_text passed to extract_challenge_details. Skipping.")
        return None

    try:
        client = _get_genai_client()
    except ValueError as e:
        logger.error("%s", e)
        return None

    prompt = CHALLENGE_EXTRACTION_PROMPT_TEMPLATE.format(
        title=title,
        url=url,
        full_text=full_text,
    )

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        temperature=0.1,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    # Attempt 1: Standard generation with JSON mime type
    logger.info("Calling Gemini (%s) for challenge: %s", model, title)
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=config,
        )
        raw_output = response.text or ""
        cleaned = _clean_json_text(raw_output)
        return json.loads(cleaned)
    except (json.JSONDecodeError, APIError) as first_err:
        logger.warning(
            "First extraction attempt encountered an issue (%s). Retrying once with strict prompt...",
            first_err,
        )

    # Attempt 2 (Retry): Re-send with explicit strict JSON reminder
    try:
        retry_contents = [
            prompt,
            STRICT_JSON_RETRY_PROMPT,
        ]
        response = client.models.generate_content(
            model=model,
            contents=retry_contents,
            config=config,
        )
        raw_output = response.text or ""
        cleaned = _clean_json_text(raw_output)
        return json.loads(cleaned)
    except Exception as retry_err:
        logger.error(
            "Failed to extract challenge details with Gemini after retry: %s",
            retry_err,
        )
        return None
