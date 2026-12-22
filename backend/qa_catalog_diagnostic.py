from playwright.sync_api import sync_playwright

BASE = "https://shop.qaautomationlabs.com/"
CATEGORIES = [
    "shop.php",
    "mens-wear.php",
    "womens-wear.php",
    "kids-wear.php",
    "electronics.php",
]

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()

    try:
        # Authenticate first and preserve the same browser session.
        response = page.goto(
            BASE, wait_until="domcontentloaded", timeout=30000
        )
        print("LOGIN HTTP:", response.status if response else None)

        page.locator("#autofillDemo").click(timeout=15000)
        page.locator("#email").wait_for(state="visible", timeout=10000)
        page.locator("#loginBtn").click(timeout=15000)
        page.wait_for_timeout(1500)

        print("LOGIN RESULT URL:", page.url)
        print("LOGIN TITLE:", page.title())

        if "/shop.php" not in page.url:
            print("LOGIN DID NOT REACH SHOP. Stopping safely.")
            raise SystemExit(1)

        for path in CATEGORIES:
            print("\n" + "=" * 55)
            print("PAGE:", path)

            response = page.goto(
                BASE + path,
                wait_until="domcontentloaded",
                timeout=30000,
            )
            page.wait_for_timeout(1000)

            print("HTTP:", response.status if response else None)
            print("FINAL URL:", page.url)
            print("TITLE:", page.title())
            print("BODY:")
            print(page.locator("body").inner_text()[:1800])

            print("LINKS:")
            for link in page.locator("a[href]").all()[:80]:
                href = link.get_attribute("href") or ""
                text = link.inner_text().strip().replace("\n", " ")
                if text:
                    print(repr(text[:70]), "->", href)

            print("IMAGES:")
            for img in page.locator("img").all()[:20]:
                print(
                    repr(img.get_attribute("alt")),
                    "->",
                    repr(img.get_attribute("src"))
                )

            print("PRICE ELEMENTS:")
            for item in page.locator(
                "[class*='price'], [id*='price'], [data-testid*='price']"
            ).all()[:30]:
                try:
                    text = item.inner_text().strip()
                    if text:
                        print(
                            repr(item.get_attribute("class")),
                            repr(text[:100])
                        )
                except Exception:
                    pass

    except Exception as exc:
        print("DIAGNOSTIC ERROR:", type(exc).__name__, str(exc)[:250])

    finally:
        browser.close()
