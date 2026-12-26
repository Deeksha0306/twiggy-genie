import os
import sys

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or None, args=["--no-sandbox"]
    )
    for width in [390, 1280]:
        context = b.new_context(viewport={"width": width, "height": 860})
        p = context.new_page()
        p.set_default_timeout(8000)
        p.on("pageerror", lambda err: print(err))
        p.goto(sys.argv[1])
        p.click("#guest")
        p.wait_for_selector("article")
        p.click("#quick button:first-child")
        p.wait_for_selector("#quote button")
        p.wait_for_timeout(350)
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        p.click("#quote button")
        p.wait_for_selector("#tracking button")
        p.wait_for_timeout(250)
        p.click("#tracking button")
        p.locator("#tracking").get_by_text("CANCELLED").wait_for()
        print(width, "demo → preview → order → cancel passed")
        context.close()
    b.close()
