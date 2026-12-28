"""Optional Chromium checks. Install Python Playwright and Chromium first."""

import asyncio
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.fixture import cleanup

root = Path(__file__).resolve().parents[1]
screens = root / ".sentinel-local" / "screenshots"


def capture(page, name):
    if "--screenshots" in sys.argv:
        screens.mkdir(exist_ok=True, parents=True)
        page.screenshot(path=screens / (name + ".png"))


def main():
    if "--login-screenshots" in sys.argv:
        screens.mkdir(exist_ok=True, parents=True)
    base = "http://127.0.0.1:" + os.getenv("SENTINEL_PORT", "4317")
    email = f"browser-{uuid.uuid4()}@example.test"
    password = "Synthetic browser passphrase"
    server = subprocess.Popen(
        [sys.executable, "-m", "tests.fixture"],
        cwd=root,
        env=dict(os.environ, SENTINEL_MODEL="gemma4:12b"),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        for line in server.stdout:
            if re.match(re.escape(base) + r"/#[0-9a-f]{64}", line):
                session_url = line.strip()
                break
        else:
            raise RuntimeError(f"Cannot start test server. Check that {base} is free.")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
            p = browser.new_page(viewport={"width": 1440, "height": 900})
            created = set()

            def remember_chat(response):
                if response.url.endswith("/new") and response.ok:
                    created.add(response.json()["chat"])

            p.on("response", remember_chat)
            errors = []
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.set_default_timeout(20000)
            p.goto(session_url)
            expect(p.locator(".auth-form.login")).to_be_visible()
            expect(p.locator("#app")).to_have_count(0)
            p.wait_for_timeout(2500)
            if "--login-screenshots" in sys.argv:
                p.screenshot(path=screens / "login.png")
            p.locator(".auth-theme").click()
            p.get_by_role("button", name="Next logo effect").click()
            expect(p.locator(".mark-vortex")).to_be_visible()
            p.mouse.move(740, 24)
            p.wait_for_timeout(850)
            if "--login-screenshots" in sys.argv:
                p.screenshot(path=screens / "login-dark.png")
            p.get_by_role("button", name="Pause animation").click()
            p.get_by_role("button", name="Play animation").click()
            p.locator(".auth-theme").click()
            p.get_by_role("button", name="Previous logo effect").click()
            p.set_viewport_size({"width": 390, "height": 844})
            p.mouse.move(165, 270)
            p.wait_for_timeout(2450)
            assert p.evaluate("document.documentElement.scrollWidth") == 390
            if "--login-screenshots" in sys.argv:
                p.screenshot(path=screens / "login-mobile.png", full_page=True)
            p.get_by_role("button", name="Previous logo effect").click()
            expect(p.locator(".mark-ripple")).to_be_visible()
            p.get_by_role("button", name="Create account").click()
            p.locator("#display-name").fill("Sample User")
            p.locator("#email").fill(email)
            p.locator("#password").fill(password)
            p.get_by_role("button", name="Show password").click()
            expect(p.locator("#password")).to_have_attribute("type", "text")
            p.locator("#confirmation").fill("Mismatch")
            p.locator(".auth-submit").click()
            expect(p.get_by_role("alert")).to_contain_text("don’t match")
            p.locator("#confirmation").fill(password)
            p.locator(".auth-submit").click()
            recovery_code = p.locator(".backup-key code").inner_text()
            p.locator(".recovery input").check()
            p.locator(".auth-submit").click()
            expect(p.locator("#app")).to_be_visible()
            p.set_viewport_size({"width": 1440, "height": 900})
            assert "#" not in p.url
            capture(p, "light")
            p.locator("#theme").click()
            p.mouse.move(900, 10)
            p.wait_for_timeout(200)
            capture(p, "dark")
            p.locator("#settings").click()
            expect(p.get_by_label("Default chat model", exact=True)).to_be_visible()
            expect(p.locator(".preferences")).to_contain_text("2 local chat models")
            expect(p.locator(".preferences")).not_to_contain_text("nomic-embed-text")
            p.get_by_label("Coding model", exact=True).select_option("local-coder:4b")
            p.get_by_label("Documents model", exact=True).select_option("gemma4:12b")
            expect(p.get_by_label("Vision model", exact=True).locator("option")).to_have_count(2)
            p.get_by_role("button", name="Refresh", exact=True).click()
            expect(p.locator(".pref-bottom")).to_contain_text("refreshed")
            capture(p, "settings")
            p.get_by_role("button", name="Preferences", exact=True).click()
            p.get_by_label("Reply detail").select_option("short")
            p.get_by_role("switch", name="Enter to send").click()
            p.get_by_role("switch", name="Background particles").click()
            expect(p.locator("main .particles-container")).to_have_count(0)
            p.get_by_role("switch", name="Larger text").click()
            expect(p.locator("main")).to_have_class("large-text")
            p.get_by_role("button", name="System", exact=True).click()
            expect(p.locator(".preferences")).to_contain_text("Hybrid search")
            p.locator("#close").click()
            p.reload()
            p.locator("#input").fill("Write Python code")
            p.locator("#input").press("Enter")
            expect(p.locator(".assistant")).to_have_count(0)
            p.locator("#input").press("Control+Enter")
            expect(p.locator(".assistant .kind")).to_contain_text("local-coder:4b")
            p.locator("#model").click()
            expect(p.get_by_label("Coding model", exact=True)).to_have_value("local-coder:4b")
            p.set_viewport_size({"width": 390, "height": 844})
            assert p.locator(".settings-dialog").evaluate(
                "(el) => el.scrollWidth <= el.clientWidth"
            )
            p.get_by_role("button", name="Reset models").click()
            p.get_by_role("button", name="Preferences", exact=True).click()
            p.get_by_role("button", name="Reset preferences").click()
            p.locator("#close").click()
            p.set_viewport_size({"width": 1440, "height": 900})
            p.locator("#more").click()
            p.get_by_text("Delete chat", exact=True).click()
            p.get_by_text("Delete permanently").click()
            expect(p.locator(".assistant")).to_have_count(0)
            p.locator("#input").fill("Translate this to German: Good morning")
            expect(p.locator("#local")).to_contain_text("Translation")
            p.locator("#input").fill("What is in this photo?")
            expect(p.locator(".suggestion button")).to_have_text("Attach a photo")
            p.locator("#input").fill("Scan diagrams in my PPT")
            expect(p.locator(".suggestion button")).to_have_text("Scan slides or PDF")
            p.locator("#input").fill("What is the renewal budget?")
            p.locator("#picker").set_input_files(
                root / "frontend" / "examples" / "committee-notes.txt"
            )
            expect(p.locator(".file")).to_have_count(1)
            expect(p.locator("#mode")).to_have_value("auto")
            expect(p.locator("#input")).to_have_value("What is the renewal budget?")
            p.locator("#send").click()
            expect(p.locator(".assistant .answer")).to_contain_text("350 euros")
            p.locator("summary").click()
            expect(p.locator("blockquote")).to_contain_text("committee approved")
            capture(p, "sources")
            with p.expect_download() as dl:
                p.locator("#export").click()
            assert "350 euros" in dl.value.path().read_text()
            p.context.grant_permissions(["clipboard-read", "clipboard-write"])
            p.locator("#history .current .chat-actions").click()
            p.get_by_role("menuitem", name="Copy link").click()
            expect(p.locator(".chat-notice")).to_contain_text("copied")
            link = p.evaluate("navigator.clipboard.readText()")
            assert link == p.url and link.startswith(base + "/#chat=")
            p.goto("about:blank")
            p.goto(link)
            expect(p.locator(".file.on")).to_have_count(1)
            expect(p.locator(".assistant .answer")).to_contain_text("350 euros")
            p.set_viewport_size({"width": 390, "height": 844})
            p.locator("#input").fill("Translate this to French: Thanks!")
            expect(p.locator("#mode option:checked")).to_contain_text("Translation")
            assert p.evaluate("document.documentElement.scrollWidth") == 390
            p.locator("#send").click()
            expect(p.locator(".assistant .answer").last).to_have_text("Sample answer.")
            expect(p.locator(".user").last.locator("small")).to_have_count(0)
            p.locator("#mode").select_option("extract")
            p.locator("#input").fill("What was the budget?")
            p.locator("#send").click()
            expect(p.locator(".assistant .answer").last).to_contain_text("350 euros")
            expect(p.locator("#mode")).to_have_value("auto")
            capture(p, "mobile")
            p.locator("#menu").click()
            p.locator("#new").click()
            p.locator("#input").fill("Hello")
            p.locator("#input").press("Enter")
            expect(p.locator(".assistant .answer")).to_have_text("Sample answer.")
            p.locator("#more").click()
            p.locator("#title-input").fill("Essay draft")
            p.get_by_role("button", name="Rename").click()
            expect(p.locator("#history button").first).to_contain_text("Essay draft")
            p.locator("#more").click()
            p.get_by_text("Pin chat", exact=True).click()
            p.locator("#menu").click()
            expect(p.get_by_text("Pinned", exact=True)).to_be_visible()
            p.locator("#history .chat-row").last.locator(".chat-actions").click()
            p.get_by_role("menuitem", name="Rename").click()
            p.locator("#title-input").fill("Earlier upload")
            p.locator("#title-input").press("Enter")
            expect(p.locator("#history .current")).to_contain_text("Essay draft")
            expect(p.locator(".chat-open").last).to_have_text("Earlier upload")
            p.locator("#search").fill("essay")
            expect(p.locator("#history .chat-row")).to_have_count(1)
            p.locator("#example").click()
            expect(p.locator("#input")).to_have_value(
                "What budget did the committee approve for the contract renewal?"
            )
            p.locator("#send").click()
            expect(p.locator(".assistant .answer")).to_contain_text("350 euros")
            p.get_by_role("button", name="Remove committee-notes.txt").click()
            p.get_by_role("button", name="Remove file", exact=True).click()
            expect(p.locator(".file")).to_have_count(0)
            p.locator("#more").click()
            p.get_by_text("Delete chat", exact=True).click()
            p.get_by_text("Delete permanently").click()
            expect(p.locator(".assistant")).to_have_count(0)
            # Remove the other synthetic conversations before locking the session.
            for chat in created:
                result = p.request.post(
                    base + "/delete",
                    headers={"Origin": base, "X-Sentinel": "local"},
                    data={"chat": chat},
                )
                assert result.status in (200, 404)
            p.locator("#menu").click()
            p.locator("#lock").click()
            p.get_by_role("dialog").get_by_text("Sign out", exact=True).click()
            expect(p.locator("#unlock")).to_contain_text("signed out")
            p.get_by_role("button", name="Forgot password?").click()
            p.locator("#email").fill(email)
            p.locator("#recovery-code").fill(recovery_code)
            new_password = password + " again"
            p.locator("#password").fill(new_password)
            p.locator("#confirmation").fill(new_password)
            p.locator(".auth-submit").click()
            expect(p.locator(".backup-key code")).not_to_have_text(recovery_code)
            p.locator(".recovery input").check()
            p.locator(".auth-submit").click()
            p.locator("#password").fill(new_password)
            p.get_by_label("Remember me").check()
            p.locator(".auth-submit").click()
            expect(p.locator("#app")).to_be_visible()
            assert not errors, errors
            print("Chromium checks passed with simulated model responses.")
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
        asyncio.run(cleanup(email))


if __name__ == "__main__":
    main()
