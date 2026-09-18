"""
Test script for deadline validation & year hallucination fix
=============================================================
1. Unit tests for _validate_and_fix_deadline safety net with past years.
2. End-to-end extraction and planning test on the real Weekend Challenge text.
"""

from datetime import datetime
import json
from gemini_extract import _validate_and_fix_deadline, extract_challenge_details
from gemini_plan import generate_implementation_plan
from scraper import scrape_challenge_detail

def test_safety_net():
    print("=" * 60)
    print("TEST 1: Code Safety Net (_validate_and_fix_deadline)")
    print("=" * 60)
    mock_now = datetime(2026, 9, 19)

    # Past year 2021 should be corrected to 2026
    input_past = "September 21, 2021, 1:00 PM PT (September 21, 8:00 PM UTC)"
    fixed = _validate_and_fix_deadline(input_past, current_dt=mock_now)
    print(f"Input:  {input_past}")
    print(f"Fixed:  {fixed}")
    assert "2026" in fixed, f"Expected 2026 in fixed deadline, got: {fixed}"
    assert "2021" not in fixed, f"Past year 2021 still found in: {fixed}"
    print(">>> PASS: Past year 2021 correctly replaced with 2026\n")

    # Already valid future date remains unchanged
    input_valid = "October 2, 2026"
    fixed_valid = _validate_and_fix_deadline(input_valid, current_dt=mock_now)
    assert fixed_valid == "October 2, 2026"
    print(">>> PASS: Current year 2026 preserved\n")

def test_live_extraction_and_planning():
    print("=" * 60)
    print("TEST 2: Live Gemini Extraction & Planning on Weekend Challenge")
    print("=" * 60)
    url = "https://builder.aws.com/content/3JQdqqBy4Dz5chUEbku3ooeDiXh/weekend-challenge-connect-your-ai-coding-agent-to-aws"
    print("Scraping detail text...")
    text = scrape_challenge_detail(url)
    assert text, "Failed to scrape challenge detail text"

    print("Running Gemini extraction with current date context...")
    extracted = extract_challenge_details(text, "Weekend Challenge: Connect your AI coding agent to AWS", url)
    print("\nEXTRACTED JSON:")
    print(json.dumps(extracted, indent=2))

    deadline = extracted.get("deadline") or ""
    assert "2026" in deadline, f"Expected 2026 in extracted deadline, got: {deadline}"
    assert "2021" not in deadline, f"Extracted deadline contains hallucinated past year 2021: {deadline}"
    print(f"\n>>> PASS: Extracted deadline correctly resolved to: {deadline}")

    print("\nRunning Gemini implementation plan with current date context...")
    plan = generate_implementation_plan(extracted)
    print("\nGENERATED PLAN:")
    print(json.dumps(plan, indent=2))

    plan_str = json.dumps(plan)
    assert "2021" not in plan_str, f"Plan contains hallucinated past year 2021: {plan_str}"
    print("\n>>> PASS: Plan generated without any 2021 references.")

if __name__ == "__main__":
    test_safety_net()
    test_live_extraction_and_planning()
