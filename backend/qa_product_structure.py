from playwright.sync_api import sync_playwright

BASE = "https://shop.qaautomationlabs.com/"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()

    try:
        page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
        page.locator("#autofillDemo").click(timeout=15000)
        page.locator("#email").wait_for(state="visible", timeout=10000)
        page.locator("#loginBtn").click(timeout=15000)
        page.wait_for_url("**/shop.php", timeout=15000)

        page.goto(
            BASE + "mens-wear.php",
            wait_until="domcontentloaded",
            timeout=30000,
        )

        first_product = page.locator(
            'a[href*="product.php?id="]'
        ).first

        print("PRODUCT LINK:", first_product.get_attribute("href"))
        print("PRODUCT NAME:", first_product.inner_text().strip())

        print("\nANCESTOR STRUCTURE:")
        for level in range(1, 7):
            ancestor = first_product.locator(
                "xpath=" + "/".join([".."] * level)
            )
            print(f"\n--- Parent level {level} ---")
            print(
                ancestor.evaluate(
                    """el => ({
                        tag: el.tagName,
                        className: el.className,
                        text: (el.innerText || '').trim().slice(0, 350),
                        image: el.querySelector('img')?.getAttribute('src')
                    })"""
                )
            )

    except Exception as exc:
        print("ERROR:", type(exc).__name__, str(exc)[:250])

    finally:
        browser.close()
