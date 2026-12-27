import os, sys, secrets
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or None, args=["--no-sandbox"]
    )
    for width in [390, 1280]:
        ctx = b.new_context(
            viewport={"width": width, "height": 860},
            permissions=["geolocation"] if width == 390 else [],
            geolocation={"latitude": 12.97, "longitude": 77.59},
        )
        p = ctx.new_page()
        p.set_default_timeout(6000)
        p.goto(sys.argv[1])
        p.click("#join")
        assert not p.is_visible("#login") and not p.locator("#lat").count()
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        p.fill("#email", secrets.token_hex(8) + "@example.invalid")
        p.fill("#password", secrets.token_hex(10))
        p.click("#locate")
        p.wait_for_function(
            "!document.querySelector('#where').textContent.includes('Waiting')"
        )
        p.click("#save")
        p.wait_for_selector("article")
        p.click("#summary")
        assert p.is_visible("#reset") == (width == 390)
        assert not p.locator("#choices input:checked").count()
        print(width, "signup, empty allergies and location passed")
        ctx.close()
    b.close()
