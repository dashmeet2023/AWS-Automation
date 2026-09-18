"""
Test script for Part 4: Implementation Planner comparison
=========================================================
Runs gemini_plan.py against both the light Weekend Challenge and the
competitive $5K Zero to Shipped Hackathon.
"""

import json
from gemini_plan import generate_implementation_plan

weekend_challenge = {
    "challenge_title": "Weekend Challenge: Connect your AI coding agent to AWS",
    "brief_summary": "Participants are asked to connect their AI coding agent to their AWS account as a warm-up for the upcoming Zero to Shipped hackathon. Afterward, they must leave a comment on the challenge article sharing one thing they learned and one idea on how the coding agent can help them build or save time.",
    "deadline": "September 21, 1:00 PM PT (September 21, 8:00 PM UTC)",
    "prize": "$100 in AWS credits",
    "swag": None,
    "technical_requirements": [
        "AI coding agent",
        "AWS account"
    ],
    "judging_criteria": [],
    "difficulty_estimate": "beginner"
}

zero_to_shipped_hackathon = {
    "challenge_title": "Zero to Shipped",
    "brief_summary": "Connect a coding agent to AWS, build a real and original application, and ship it live for a chance to win prizes. Participants must choose one of five app categories (Workplace efficiency, Daily life enhancement, Commercial potential, Personal expression, Social good) and one lane (Community or Startup), and publish a Builder Center article about their project.",
    "deadline": "October 2, 2026",
    "prize": "$5,000 in AWS credits",
    "swag": "AWS Builder swag bundle (jacket, backpack, and keyboard)",
    "technical_requirements": [
        "A coding agent connected to the AWS console with documented proof of connection",
        "A live application running on AWS reachable by a public URL",
        "App category tag and lane tag added on the project in Builder Center",
        "Builder Center article covering the project, development process, how the coding agent helped, category, lane, and link to the live app"
    ],
    "judging_criteria": [
        "Creativity and storytelling",
        "Technical innovation",
        "Community and market impact",
        "Communication quality"
    ],
    "difficulty_estimate": "intermediate"
}

def main():
    print("=" * 70)
    print("  TEST 1: WEEKEND CHALLENGE IMPLEMENTATION PLAN")
    print("=" * 70)
    plan_weekend = generate_implementation_plan(weekend_challenge)
    print(json.dumps(plan_weekend, indent=2, ensure_ascii=False))

    print("\n" + "=" * 70)
    print("  TEST 2: ZERO TO SHIPPED HACKATHON IMPLEMENTATION PLAN")
    print("=" * 70)
    plan_hackathon = generate_implementation_plan(zero_to_shipped_hackathon)
    print(json.dumps(plan_hackathon, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
