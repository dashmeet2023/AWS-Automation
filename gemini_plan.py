"""
Challenge Implementation Planner (Part 4 of 7)
================================================
Generates concrete, stakes-aware implementation plans from structured
challenge metadata using Gemini models.
"""

import json
import logging
import os
import re
from datetime import datetime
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
# Confirmed available model on Google AI Studio
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# ---------------------------------------------------------------------------
# Prompt Template
# ---------------------------------------------------------------------------
CHALLENGE_PLAN_PROMPT_TEMPLATE = """You are an experienced cloud architect and developer advocate creating a pragmatic, highly actionable implementation plan for a developer participating in an AWS challenge or hackathon.

Today's date is {current_date}.

CHALLENGE METADATA:
Title: {challenge_title}
Summary: {brief_summary}
Deadline: {deadline}
Prize: {prize}
Swag: {swag}
Technical Requirements: {technical_requirements}
Judging Criteria: {judging_criteria}
Difficulty Estimate: {difficulty_estimate}

PLANNING INSTRUCTIONS & STAKES AWARENESS:
1. 'approach_summary':
   - 2-3 sentences explaining the overarching technical strategy and workflow.
2. 'step_by_step_plan':
   - An ordered array of concrete, actionable steps covering setup, implementation, testing, and submission.
   - Ground every step in the challenge's stated technical requirements.
3. 'time_estimate':
   - A realistic estimate to complete the entire challenge (e.g., "1-2 hours", "3-5 hours", "1-2 weeks").
   - DO NOT inflate simple weekend tasks or participation prompts into massive projects. Match the estimate to the actual scope.
4. 'standout_tips':
   - Array of 2 to 4 concrete ideas for what makes a submission notable versus a bare-minimum entry.
   - CRITICAL STAKES-ADAPTATION RULE:
     * If 'judging_criteria' is empty or the challenge is low-stakes (e.g. weekend warm-up or comment-based raffle), keep tips practical, grounded, and focused on genuine learning value. Do NOT invent elaborate competitive strategies for a casual challenge.
     * If 'judging_criteria' is present (e.g. competitive hackathon with formal scoring and large prizes), align tips directly to winning dimensions (innovation, storytelling, live architecture, demonstrable impact).
5. 'common_pitfalls':
   - Array of 1 to 3 likely mistakes or stumbling blocks to avoid (e.g., IAM permission errors, missed tags, failing the ship gate, unverified public endpoints).
6. 'date_consistency':
   - Today's date is {current_date}. If you reference dates in your plan (e.g. deadlines in pitfalls or steps), use the correct current or upcoming year. NEVER output a past year like 2021.

Return ONLY valid JSON matching this exact structure:
{{
  "approach_summary": "string",
  "step_by_step_plan": [
    "string"
  ],
  "time_estimate": "string",
  "standout_tips": [
    "string"
  ],
  "common_pitfalls": [
    "string"
  ]
}}
"""

STRICT_JSON_RETRY_PROMPT = """Your previous response was not valid JSON.
Please re-output the implementation plan as ONLY raw valid JSON with no markdown formatting, no code fences, and no surrounding text.
"""


def _get_genai_client() -> genai.Client:
    """
    Initialize and return a google-genai Client using GEMINI_API_KEY from env.
    Never logs or prints the key.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set. Please ensure GEMINI_API_KEY is defined in .env."
        )
    return genai.Client(api_key=api_key)


def _clean_json_text(text: str) -> str:
    """Strip code fences, whitespace, or preamble from model output if present."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def generate_implementation_plan(
    challenge_json: dict[str, Any],
    model: str = DEFAULT_MODEL,
    current_dt: Optional[datetime] = None,
) -> Optional[dict[str, Any]]:
    """
    Generate a tailored implementation plan from structured challenge JSON.

    Args:
        challenge_json: Dictionary of structured challenge metadata from Part 3.
        model: Gemini model identifier.
        current_dt: Optional datetime override for testing.

    Returns:
        Dictionary containing approach_summary, step_by_step_plan,
        time_estimate, standout_tips, and common_pitfalls; or None on error.
    """
    if not challenge_json:
        logger.warning("Empty challenge_json passed to generate_implementation_plan.")
        return None

    try:
        client = _get_genai_client()
    except ValueError as e:
        logger.error("%s", e)
        return None

    now = current_dt or datetime.now()
    current_date_str = now.strftime("%B %d, %Y")

    # Format prompt safely with defaults
    prompt = CHALLENGE_PLAN_PROMPT_TEMPLATE.format(
        challenge_title=challenge_json.get("challenge_title", "Unknown Challenge"),
        brief_summary=challenge_json.get("brief_summary", "No summary provided."),
        deadline=challenge_json.get("deadline") or "Not stated",
        prize=challenge_json.get("prize") or "None mentioned",
        swag=challenge_json.get("swag") or "None mentioned",
        technical_requirements=json.dumps(challenge_json.get("technical_requirements", [])),
        judging_criteria=json.dumps(challenge_json.get("judging_criteria", [])),
        difficulty_estimate=challenge_json.get("difficulty_estimate", "intermediate"),
        current_date=current_date_str,
    )

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        temperature=0.2,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    logger.info(
        "Calling Gemini (%s) for implementation plan: %s",
        model,
        challenge_json.get("challenge_title"),
    )

    # Attempt 1: Standard generation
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
            "Plan generation attempt 1 issue (%s). Retrying once with strict prompt...",
            first_err,
        )

    # Attempt 2: Retry with explicit strict JSON reminder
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
            "Failed to generate implementation plan with Gemini after retry: %s",
            retry_err,
        )
        return None
