
"""
AGENT KANNAYIRAM
Authorized E-commerce Demo Browser Connector

Approved sites:
1. QA Automation Labs Demo Store
2. SauceDemo

Features:
- Exact-host HTTPS validation
- Demo authentication
- Read-only product catalog extraction
- Product name, price, URL, image, and metadata extraction
- JSON evidence preservation
- SHA-256 evidence hashing
- Playwright synchronous API executed in a worker thread
- HTTP status, final URL, and page title checks

Safety:
- No cart or checkout operations
- No purchases
- No authentication bypass
- No navigation outside approved hosts
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError,
)


# =========================================================
# PATHS
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

REPORTS_DIR = PROJECT_ROOT / "reports"
SMOKE_DIR = REPORTS_DIR / "ecommerce_smoke"
CATALOG_DIR = REPORTS_DIR / "ecommerce_catalog"

SMOKE_DIR.mkdir(parents=True, exist_ok=True)
CATALOG_DIR.mkdir(parents=True, exist_ok=True)


# =========================================================
# APPROVED TEST SITES
# =========================================================

SITES: dict[str, dict[str, Any]] = {
    "ecommerce_test_a": {
        "name": "QA Automation Labs Demo Store",
        "base_url": "https://shop.qaautomationlabs.com/",
        "host": "shop.qaautomationlabs.com",
        "auth_type": "qa_demo",
        "category_pages": [
            "mens-wear.php",
            "womens-wear.php",
            "kids-wear.php",
            "electronics.php",
        ],
    },
    "ecommerce_test_b": {
        "name": "SauceDemo",
        "base_url": "https://www.saucedemo.com/",
        "host": "www.saucedemo.com",
        "auth_type": "saucedemo_demo",
    },
}

DEFAULT_TIMEOUT_MS = 15000
NAVIGATION_TIMEOUT_MS = 30000


# =========================================================
# GENERAL HELPERS
# =========================================================

def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


def safe_filename(value: str) -> str:
    """Return a filesystem-safe filename component."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value)


def sha256_file(file_path: Path) -> str:
    """Calculate the SHA-256 hash of a file."""
    digest = hashlib.sha256()

    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def save_json_evidence(
    data: dict[str, Any],
    output_dir: Path,
    prefix: str,
) -> dict[str, str]:
    """Save JSON evidence and return its path and SHA-256 hash."""
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    filename = f"{safe_filename(prefix)}_{timestamp}.json"
    file_path = output_dir / filename

    file_path.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
            default=str,
        ),
        encoding="utf-8",
    )

    return {
        "evidence_file": str(file_path.resolve()),
        "evidence_sha256": sha256_file(file_path),
    }


def get_site(connector_id: str) -> dict[str, Any]:
    """Return configuration for an approved connector only."""
    site = SITES.get(connector_id)

    if site is None:
        raise ValueError(
            f"Unsupported connector_id: {connector_id}. "
            f"Approved connectors: {', '.join(SITES)}"
        )

    return site


def validate_approved_url(
    url: str,
    expected_host: str,
) -> bool:
    """Allow HTTPS URLs on the exact approved hostname."""
    try:
        parsed = urlparse(url)

        return (
            parsed.scheme.lower() == "https"
            and (parsed.hostname or "").lower()
            == expected_host.lower()
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        )
    except (TypeError, ValueError):
        return False


def safe_navigate(
    page,
    url: str,
    expected_host: str,
) -> None:
    """Navigate only to an approved HTTPS URL."""
    if not validate_approved_url(url, expected_host):
        raise ValueError(
            f"Blocked navigation to unapproved URL: {url}"
        )

    page.goto(
        url,
        wait_until="domcontentloaded",
        timeout=NAVIGATION_TIMEOUT_MS,
    )

    if not validate_approved_url(page.url, expected_host):
        raise RuntimeError(
            "Navigation ended outside the approved host: "
            f"{page.url}"
        )


def safe_page_title(page) -> str:
    try:
        return page.title()
    except Exception:
        return ""


def safe_http_status(response) -> int | None:
    try:
        return response.status if response else None
    except Exception:
        return None


# =========================================================
# QA AUTOMATION LABS AUTHENTICATION
# =========================================================

def _login_qa_demo(page) -> dict[str, Any]:
    """Authenticate using the site's own demo autofill control."""
    expected_host = SITES["ecommerce_test_a"]["host"]

    if not validate_approved_url(page.url, expected_host):
        return {
            "status": "authentication_failed",
            "message": (
                "The current page is not on the approved QA host."
            ),
        }

    try:
        autofill = page.locator("#autofillDemo")

        if autofill.count() == 0 or not autofill.is_visible():
            return {
                "status": "authentication_not_configured",
                "message": (
                    "The site's demo autofill button was not found. "
                    "No credentials were submitted."
                ),
            }

        autofill.click(timeout=DEFAULT_TIMEOUT_MS)

        email_input = page.locator("#email")
        password_input = page.locator("#password")

        email_input.wait_for(
            state="visible",
            timeout=DEFAULT_TIMEOUT_MS,
        )
        password_input.wait_for(
            state="visible",
            timeout=DEFAULT_TIMEOUT_MS,
        )

        email_value = email_input.input_value().strip()
        password_value = password_input.input_value()

        if not email_value or not password_value:
            return {
                "status": "authentication_not_configured",
                "message": (
                    "The demo autofill control did not populate "
                    "both login fields."
                ),
            }

        login_button = page.locator("#loginBtn")

        if login_button.count() == 0:
            return {
                "status": "authentication_failed",
                "message": "The expected login button was not found.",
            }

        login_button.click(timeout=DEFAULT_TIMEOUT_MS)

        try:
            page.wait_for_load_state(
                "domcontentloaded",
                timeout=10000,
            )
        except PlaywrightTimeoutError:
            pass

        try:
            page.wait_for_timeout(1000)
        except Exception:
            pass

        if not validate_approved_url(page.url, expected_host):
            return {
                "status": "authentication_failed",
                "message": "Login navigated outside the approved host.",
            }

        if urlparse(page.url).path.rstrip("/").endswith("/shop.php"):
            return {
                "status": "authenticated",
                "message": (
                    "Demo login succeeded; the expected shop page "
                    "was reached."
                ),
            }

        return {
            "status": "authentication_failed",
            "message": (
                "Login did not reach the expected shop page. "
                f"Current URL: {page.url}"
            ),
        }

    except PlaywrightTimeoutError:
        return {
            "status": "authentication_failed",
            "message": "Timed out while checking the demo login.",
        }

    except Exception as exc:
        return {
            "status": "authentication_failed",
            "message": f"{type(exc).__name__}: {str(exc)[:300]}",
        }


# =========================================================
# SAUCEDEMO AUTHENTICATION
# =========================================================

def _login_saucedemo(page) -> dict[str, Any]:
    """Authenticate to the SauceDemo test environment."""
    expected_host = SITES["ecommerce_test_b"]["host"]

    if not validate_approved_url(page.url, expected_host):
        return {
            "status": "authentication_failed",
            "message": (
                "The current page is not on the approved SauceDemo host."
            ),
        }

    username = os.getenv("SAUCEDEMO_USERNAME", "standard_user")
    password = os.getenv("SAUCEDEMO_PASSWORD", "secret_sauce")

    if not username or not password:
        return {
            "status": "authentication_not_configured",
            "message": "SauceDemo test credentials are empty.",
        }

    try:
        page.locator('[data-test="username"]').fill(username)
        page.locator('[data-test="password"]').fill(password)
        page.locator('[data-test="login-button"]').click()

        try:
            page.wait_for_load_state(
                "domcontentloaded",
                timeout=10000,
            )
        except PlaywrightTimeoutError:
            pass

        try:
            page.locator(".inventory_list").wait_for(
                state="visible",
                timeout=10000,
            )

            if not validate_approved_url(page.url, expected_host):
                return {
                    "status": "authentication_failed",
                    "message": "Login navigated outside the approved host.",
                }

            return {
                "status": "authenticated",
                "message": "SauceDemo inventory was detected.",
            }

        except PlaywrightTimeoutError:
            error_locator = page.locator('[data-test="error"]')
            error_text = ""

            try:
                if error_locator.count() > 0:
                    error_text = error_locator.inner_text().strip()
            except Exception:
                pass

            return {
                "status": "authentication_failed",
                "message": (
                    error_text[:300]
                    if error_text
                    else (
                        "SauceDemo inventory was not detected "
                        "after login."
                    )
                ),
            }

    except Exception as exc:
        return {
            "status": "authentication_failed",
            "message": f"{type(exc).__name__}: {str(exc)[:300]}",
        }


def authenticate_site(
    connector_id: str,
    page,
) -> dict[str, Any]:
    """Run the authentication flow configured for an approved site."""
    site = get_site(connector_id)

    if site["auth_type"] == "qa_demo":
        return _login_qa_demo(page)

    if site["auth_type"] == "saucedemo_demo":
        return _login_saucedemo(page)

    return {
        "status": "authentication_not_configured",
        "message": "No authentication flow is configured for this site.",
    }


# =========================================================
# PRODUCT EXTRACTION HELPERS
# =========================================================

def clean_text(value: str | None) -> str:
    """Normalize whitespace in extracted text."""
    if not value:
        return ""

    return re.sub(r"\s+", " ", value).strip()


def first_visible_text(
    card,
    selectors: list[str],
) -> str:
    """Return the first non-empty text from supplied selectors."""
    for selector in selectors:
        try:
            locator = card.locator(selector).first

            if locator.count() > 0:
                value = clean_text(
                    locator.inner_text(timeout=1500)
                )

                if value:
                    return value

        except Exception:
            continue

    return ""


def first_attribute(
    card,
    selectors: list[str],
    attribute: str,
) -> str:
    """Return the first non-empty attribute from supplied selectors."""
    for selector in selectors:
        try:
            locator = card.locator(selector).first

            if locator.count() > 0:
                value = locator.get_attribute(
                    attribute,
                    timeout=1500,
                )

                if value:
                    return value.strip()

        except Exception:
            continue

    return ""


def extract_metadata(card) -> dict[str, str]:
    """
    Extract clean size, color, and category metadata.

    Preserve line boundaries so category labels and action buttons
    do not become part of the color value.
    """
    metadata: dict[str, str] = {}

    try:
        raw_text = card.inner_text(timeout=2000)
    except Exception:
        return metadata

    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in raw_text.splitlines()
        if line.strip()
    ]

    category_pattern = re.compile(
        r"\b(?:Men|Women|Kids)\s*-\s*"
        r"(?:Formal|Footwear|Casual|Electronics)\b",
        re.IGNORECASE,
    )

    for line in lines:
        # Size: S, Size: M, Size: 42, etc.
        size_match = re.search(
            r"\bSize\s*:\s*([^|,\n]+)",
            line,
            re.IGNORECASE,
        )

        if size_match:
            size = size_match.group(1).strip()

            size = re.split(
                r"\s+(?:Color|Category)\s*:",
                size,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip()

            if size:
                metadata["size"] = size

        # Color: White
        color_match = re.search(
            r"\bColor\s*:\s*(.*)",
            line,
            re.IGNORECASE,
        )

        if color_match:
            color = color_match.group(1).strip()

            # Remove a category label or button text appended to color.
            color = re.split(
                r"\s+(?:Men|Women|Kids)\s*-\s*"
                r"(?:Formal|Footwear|Casual|Electronics)\b"
                r"|\s+Add to Cart\b"
                r"|\s+Category\s*:",
                color,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip()

            if color:
                metadata["color"] = color

        # Explicitly labelled category.
        category_match = re.search(
            r"\bCategory\s*:\s*([^|,\n]+)",
            line,
            re.IGNORECASE,
        )

        if category_match:
            category = category_match.group(1).strip()

            category = re.split(
                r"\s+Add to Cart\b",
                category,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip()

            if category:
                metadata["category"] = category

        # Some QA product cards show "Women - Formal" without
        # an explicit "Category:" label.
        if "category" not in metadata:
            category_match = category_pattern.search(line)

            if category_match:
                metadata["category"] = category_match.group(0).strip()

    return metadata


def extract_qa_price(card) -> str | None:
    """
    Extract a price from visible product-card text.

    The QA demo displays prices as standalone text lines and
    does not consistently use a price-specific CSS class.
    """
    try:
        text = card.inner_text(timeout=2000)
    except Exception:
        return None

    for line in text.splitlines():
        candidate = line.strip()

        if re.fullmatch(
            r"\$\s*\d+(?:,\d{3})*(?:\.\d{1,2})?",
            candidate,
        ):
            return re.sub(r"\s+", "", candidate)

    return None


# =========================================================
# PRODUCT CATALOG EXTRACTION
# =========================================================

def _extract_public_products(
    page,
    connector_id: str,
) -> list[dict[str, Any]]:
    """
    Extract visible catalog information from approved demo sites.

    QA Automation Labs:
        Visits all four category pages in the authenticated session.

    SauceDemo:
        Extracts inventory items from the current inventory page.

    No cart, checkout, or purchase actions are performed.
    """
    site = get_site(connector_id)
    expected_host = site["host"]

    if not validate_approved_url(page.url, expected_host):
        raise ValueError(
            "Product extraction blocked on an unapproved URL."
        )

    products: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    # -----------------------------------------------------
    # QA AUTOMATION LABS
    # -----------------------------------------------------

    if connector_id == "ecommerce_test_a":
        base_url = site["base_url"]
        category_pages = site["category_pages"]

        for category_path in category_pages:
            category_url = urljoin(base_url, category_path)

            if not validate_approved_url(
                category_url,
                expected_host,
            ):
                continue

            try:
                safe_navigate(
                    page,
                    category_url,
                    expected_host,
                )
            except Exception:
                continue

            cards = page.locator(".product-item")
            card_count = min(cards.count(), 100)

            for index in range(card_count):
                card = cards.nth(index)

                try:
                    link = card.locator(
                        'a[href*="product.php?id="]'
                    ).first

                    if link.count() == 0:
                        continue

                    href = link.get_attribute("href") or ""

                    if not href:
                        continue

                    product_url = urljoin(page.url, href)

                    if not validate_approved_url(
                        product_url,
                        expected_host,
                    ):
                        continue

                    if product_url in seen_urls:
                        continue

                    name = clean_text(link.inner_text())

                    if not name:
                        name = first_visible_text(
                            card,
                            [
                                ".product-name",
                                ".product-title",
                                "h1",
                                "h2",
                                "h3",
                                "h4",
                            ],
                        )

                    if not name:
                        continue

                    price = extract_qa_price(card)

                    image_src = first_attribute(
                        card,
                        ["img"],
                        "src",
                    )

                    image_url = None

                    if image_src:
                        candidate_image_url = urljoin(
                            page.url,
                            image_src,
                        )

                        if validate_approved_url(
                            candidate_image_url,
                            expected_host,
                        ):
                            image_url = candidate_image_url

                    metadata = extract_metadata(card)

                    metadata.setdefault(
                        "category_page",
                        category_path,
                    )

                    products.append({
                        "name": name,
                        "price": price,
                        "url": product_url,
                        "image_url": image_url,
                        "metadata": metadata,
                    })

                    seen_urls.add(product_url)

                except Exception:
                    continue

    # -----------------------------------------------------
    # SAUCEDEMO
    # -----------------------------------------------------

    elif connector_id == "ecommerce_test_b":
        cards = page.locator(".inventory_item")
        count = min(cards.count(), 500)

        for index in range(count):
            card = cards.nth(index)

            try:
                name = first_visible_text(
                    card,
                    [".inventory_item_name"],
                )

                price = first_visible_text(
                    card,
                    [".inventory_item_price"],
                )

                href = first_attribute(
                    card,
                    [".inventory_item_name"],
                    "href",
                )

                product_url = (
                    urljoin(page.url, href)
                    if href
                    else page.url
                )

                if not validate_approved_url(
                    product_url,
                    expected_host,
                ):
                    product_url = page.url

                image_url = first_attribute(
                    card,
                    [".inventory_item_img img"],
                    "src",
                )

                if image_url:
                    image_url = urljoin(page.url, image_url)

                    if not validate_approved_url(
                        image_url,
                        expected_host,
                    ):
                        image_url = ""

                products.append({
                    "name": name,
                    "price": price,
                    "url": product_url,
                    "image_url": image_url or None,
                    "metadata": {},
                })

            except Exception:
                continue

    return products


# =========================================================
# BROWSER: SMOKE CHECK
# =========================================================

def _run_smoke_check_sync(
    connector_id: str,
) -> dict[str, Any]:
    """Check site reachability and save evidence."""
    site = get_site(connector_id)

    result: dict[str, Any] = {
        "connector_id": connector_id,
        "site_name": site["name"],
        "requested_url": site["base_url"],
        "checked_at": utc_now(),
        "status": "error",
        "http_status": None,
        "final_url": None,
        "page_title": None,
        "error": None,
    }

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

            try:
                page = browser.new_page()
                page.set_default_timeout(DEFAULT_TIMEOUT_MS)

                response = page.goto(
                    site["base_url"],
                    wait_until="domcontentloaded",
                    timeout=NAVIGATION_TIMEOUT_MS,
                )

                result["http_status"] = safe_http_status(response)
                result["final_url"] = page.url
                result["page_title"] = safe_page_title(page)

                if not validate_approved_url(
                    page.url,
                    site["host"],
                ):
                    result["status"] = "blocked_unapproved_redirect"
                    result["error"] = (
                        "The website redirected outside the approved host."
                    )

                elif response and response.status < 400:
                    result["status"] = "verified"

                else:
                    result["status"] = "http_error"
                    result["error"] = (
                        f"Unexpected HTTP status: "
                        f"{result['http_status']}"
                    )

            finally:
                browser.close()

    except Exception as exc:
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"

    evidence = save_json_evidence(
        result,
        SMOKE_DIR,
        f"{connector_id}_smoke",
    )

    result.update(evidence)
    return result


# =========================================================
# BROWSER: CATALOG CHECK
# =========================================================

def _run_catalog_check_sync(
    connector_id: str,
) -> dict[str, Any]:
    """Authenticate to an approved test site and inspect its catalog."""
    site = get_site(connector_id)

    result: dict[str, Any] = {
        "connector_id": connector_id,
        "site_name": site["name"],
        "requested_url": site["base_url"],
        "captured_at": utc_now(),
        "status": "error",
        "http_status": None,
        "final_url": None,
        "page_title": None,
        "catalog_access": "not_attempted",
        "authentication_status": "not_attempted",
        "product_count": 0,
        "products": [],
        "error": None,
    }

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

            try:
                context = browser.new_context()

                try:
                    page = context.new_page()
                    page.set_default_timeout(DEFAULT_TIMEOUT_MS)

                    response = page.goto(
                        site["base_url"],
                        wait_until="domcontentloaded",
                        timeout=NAVIGATION_TIMEOUT_MS,
                    )

                    result["http_status"] = safe_http_status(response)
                    result["final_url"] = page.url
                    result["page_title"] = safe_page_title(page)

                    if not validate_approved_url(
                        page.url,
                        site["host"],
                    ):
                        result["status"] = "blocked_unapproved_redirect"
                        result["catalog_access"] = "blocked"
                        result["error"] = (
                            "The website redirected outside "
                            "the approved host."
                        )

                    elif response and response.status >= 400:
                        result["status"] = "http_error"
                        result["catalog_access"] = "unavailable"
                        result["error"] = (
                            f"Unexpected HTTP status: {response.status}"
                        )

                    else:
                        if connector_id == "ecommerce_test_a":
                            already_has_products = (
                                page.locator(".product-item").count() > 0
                            )
                        else:
                            already_has_products = (
                                page.locator(".inventory_item").count() > 0
                            )

                        if already_has_products:
                            auth_result = {
                                "status": "authenticated",
                                "message": (
                                    "Catalog was visible without login."
                                ),
                            }
                        else:
                            auth_result = authenticate_site(
                                connector_id,
                                page,
                            )

                        result["authentication_status"] = (
                            auth_result["status"]
                        )

                        if auth_result["status"] != "authenticated":
                            result["catalog_access"] = (
                                "authentication_unsuccessful"
                            )
                            result["status"] = auth_result["status"]
                            result["error"] = auth_result["message"]

                        else:
                            products = _extract_public_products(
                                page,
                                connector_id,
                            )

                            result["products"] = products
                            result["product_count"] = len(products)
                            result["final_url"] = page.url
                            result["page_title"] = safe_page_title(page)

                            if products:
                                result["status"] = "verified"
                                result["catalog_access"] = "accessible"
                            else:
                                result["status"] = "no_public_products"
                                result["catalog_access"] = (
                                    "authenticated_but_catalog_not_detected"
                                )
                                result["error"] = (
                                    "Authentication succeeded, but no "
                                    "supported product cards were detected."
                                )

                    result["final_url"] = (
                        result.get("final_url") or page.url
                    )
                    result["page_title"] = (
                        result.get("page_title")
                        or safe_page_title(page)
                    )

                finally:
                    context.close()

            finally:
                browser.close()

    except Exception as exc:
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"

    evidence = save_json_evidence(
        result,
        CATALOG_DIR,
        f"{connector_id}_catalog",
    )

    result.update(evidence)
    return result


# =========================================================
# ASYNC API — KEEP THESE FUNCTION NAMES FOR main.py
# =========================================================

async def check_ecommerce_site(
    connector_id: str,
) -> dict[str, Any]:
    """Async site smoke-check entry point."""
    return await asyncio.to_thread(
        _run_smoke_check_sync,
        connector_id,
    )


async def inspect_ecommerce_catalog(
    connector_id: str,
) -> dict[str, Any]:
    """Async product catalog inspection entry point."""
    return await asyncio.to_thread(
        _run_catalog_check_sync,
        connector_id,
    )


async def run_ecommerce_smoke_check(
    connector_id: str,
) -> dict[str, Any]:
    """Backward-compatible smoke-check alias."""
    return await check_ecommerce_site(connector_id)


async def run_ecommerce_catalog_check(
    connector_id: str,
) -> dict[str, Any]:
    """Backward-compatible catalog-check alias."""
    return await inspect_ecommerce_catalog(connector_id)


async def check_ecommerce_catalog(
    connector_id: str,
) -> dict[str, Any]:
    """Backward-compatible catalog inspection alias."""
    return await inspect_ecommerce_catalog(connector_id)


# =========================================================
# CONNECTOR REGISTRY
# =========================================================

def get_ecommerce_connectors() -> list[dict[str, Any]]:
    """Return the approved e-commerce connector registry."""
    return [
        {
            "id": connector_id,
            "name": site["name"],
            "category": "ecommerce",
            "mode": "live",
            "status": "configured",
            "base_url": site["base_url"],
            "description": (
                "Authorized read-only demo-site inspection. "
                "No cart or checkout operations."
            ),
        }
        for connector_id, site in SITES.items()
    ]


# =========================================================
# BACKWARD-COMPATIBLE API FUNCTIONS
# =========================================================

async def inspect_demo_site(site_id: str) -> dict[str, Any]:
    """Inspect an approved demo e-commerce website."""
    return await check_ecommerce_site(site_id)


async def inspect_demo_catalog(site_id: str) -> dict[str, Any]:
    """Inspect the product catalog of an approved demo site."""
    return await inspect_ecommerce_catalog(site_id)
