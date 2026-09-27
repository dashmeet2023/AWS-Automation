import os
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")

SESSION_FILE = "builder_session.json"
BASE_URL = "https://builder.aws.com"

def save_interactive_session():
    print("=============================================================")
    print(" 🔑 AWS BUILDER CENTER - ONE-CLICK SESSION GENERATOR")
    print("=============================================================")
    print("1. A Chrome browser window will open now.")
    print("2. Log in with your AWS Builder ID.")
    print("3. Once you see your profile dashboard, come back here and press ENTER.")
    print("-------------------------------------------------------------")

    with sync_playwright() as pw:
        # Launch browser non-headless so user can log in
        browser = pw.chromium.launch(headless=False)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        
        page.goto(BASE_URL)
        
        input("\n👉 After logging in on the browser window, press ENTER here to save session cookies: ")
        
        context.storage_state(path=SESSION_FILE)
        print(f"\n✅ SUCCESS! Session saved to '{SESSION_FILE}'.")
        print("Your automated cloud agent can now run fully authenticated!")
        browser.close()

if __name__ == "__main__":
    save_interactive_session()
