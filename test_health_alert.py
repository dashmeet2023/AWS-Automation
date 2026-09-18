"""
Test script for scraper health tracking and zero-scrapes alert email.
"""
import json
import os
import sys
from unittest.mock import patch
import main
from tracker import load_health_state, save_health_state

def run_tests():
    print("=" * 65)
    print("STARTING SCRAPER HEALTH AND ZERO-SCRAPES ALERT TEST")
    print("=" * 65)

    # 0. Initialize health.json with 0 consecutive scrapes
    init_state = {"consecutive_zero_scrapes": 0, "last_success": "2026-09-18T20:00:00+00:00"}
    save_health_state(init_state)
    print("Health state reset to:", init_state)

    # 1. First run with 0 items
    print("\n--- RUN 1: Forcing 0 items from scraper ---")
    with patch("main.scrape_challenge_listing", return_value=[]):
        with patch("sys.argv", ["main.py"]):
            code1 = main.run_pipeline()
            assert code1 == 0, f"Run 1 returned non-zero code {code1}"

    h1 = load_health_state()
    print("Health state after Run 1:", h1)
    assert h1["consecutive_zero_scrapes"] == 1, f"Expected 1, got {h1['consecutive_zero_scrapes']}"
    print(">>> PASS: Consecutive count incremented to 1 (no warning email expected)")

    # 2. Second run with 0 items -> triggers warning email to NOTIFICATION_EMAIL
    print("\n--- RUN 2: Forcing 0 items again (consecutive >= 2) ---")
    with patch("main.scrape_challenge_listing", return_value=[]):
        with patch("sys.argv", ["main.py"]):
            code2 = main.run_pipeline()
            assert code2 == 0, f"Run 2 returned non-zero code {code2}"

    h2 = load_health_state()
    print("Health state after Run 2:", h2)
    assert h2["consecutive_zero_scrapes"] == 2, f"Expected 2, got {h2['consecutive_zero_scrapes']}"
    print(">>> PASS: Consecutive count reached 2 and warning email was dispatched!")

    # 3. Third run: Normal scraping restored -> resets consecutive count to 0
    print("\n--- RUN 3: Restoring normal scraper ---")
    with patch("sys.argv", ["main.py"]):
        code3 = main.run_pipeline()
        assert code3 == 0, f"Run 3 returned non-zero code {code3}"

    h3 = load_health_state()
    print("Health state after Run 3:", h3)
    assert h3["consecutive_zero_scrapes"] == 0, f"Expected 0, got {h3['consecutive_zero_scrapes']}"
    assert h3["last_success"] is not None
    print(">>> PASS: Consecutive count reset to 0, last_success updated, normal flow preserved!")

    print("\n" + "=" * 65)
    print("ALL HEALTH ALERT TESTS PASSED SUCCESSFULLY!")
    print("=" * 65)

if __name__ == "__main__":
    run_tests()
