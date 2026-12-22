from playwright.sync_api import sync_playwright

URL = "https://shop.qaautomationlabs.com/"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()

    try:
        response = page.goto(URL, wait_until="domcontentloaded", timeout=30000)
        page.locator("#autofillDemo").wait_for(
            state="visible", timeout=15000
        )

        print("HTTP:", response.status if response else None)
        print("LOGIN PAGE:", page.url)
        print("TITLE:", page.title())

        page.locator("#autofillDemo").click()
        page.locator("#email").wait_for(state="visible", timeout=10000)

        print("EMAIL FIELD:", bool(page.locator("#email").input_value()))
        print("PASSWORD FIELD:", bool(page.locator("#password").input_value()))

        page.locator("#loginBtn").click()
        page.wait_for_timeout(2500)

        print("\nAFTER LOGIN")
        print("URL:", page.url)
        print("TITLE:", page.title())

        print("\nPRODUCT-RELATED LINKS:")
        for link in page.locator("a[href]").all()[:100]:
            href = link.get_attribute("href") or ""
            text = link.inner_text().strip().replace("\n", " ")
            if any(word in (href + " " + text).lower()
                   for word in ["product", "shop", "cart", "inventory"]):
                print(repr(text[:80]), "->", href)

        print("\nPRODUCT CARD COUNTS:")
        for selector in [
            "[data-testid*='product']",
            "[data-testid*='item']",
            ".product",
            ".product-card",
            "a[href*='product']",
        ]:
            try:
                print(selector, "=", page.locator(selector).count())
            except Exception as exc:
                print(selector, "ERROR:", str(exc)[:120])

        print("\nPAGE TEXT PREVIEW:")
        print(page.locator("body").inner_text()[:2500])

    except Exception as exc:
        print("DIAGNOSTIC ERROR:", type(exc).__name__, str(exc)[:300])

    finally:
        browser.close()
