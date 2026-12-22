
"""
AGENT KANNAYIRAM
Connector Registry

Reports the configuration and capability status of connectors.
Does not itself connect to external services.

Status meanings:
- live: A genuine external integration is operational.
- mock: A simulated connector, not connected to a real service.
- configured: A configured read-only browser connector.
- not_configured: An integration is not configured.
"""

CONNECTORS = [
    {
        "id": "messaging_test_a",
        "name": "Messaging Test Connector A",
        "category": "messaging",
        "mode": "mock",
        "status": "mock",
        "description": (
            "Placeholder for an authorized messaging test integration. "
            "No live messaging connection is implemented."
        ),
    },
    {
        "id": "messaging_test_b",
        "name": "Messaging Test Connector B",
        "category": "messaging",
        "mode": "mock",
        "status": "mock",
        "description": (
            "Placeholder for a second authorized messaging test "
            "integration. No live messaging connection is implemented."
        ),
    },
    {
        "id": "ecommerce_test_a",
        "name": "QA Automation Labs Demo Store",
        "category": "ecommerce",
        "mode": "browser",
        "status": "configured",
        "url": "https://shop.qaautomationlabs.com/",
        "description": (
            "Configured read-only Playwright browser check. "
            "Captures page metadata and saves JSON evidence with "
            "a SHA-256 integrity hash. Last tested successfully; "
            "availability is not guaranteed."
        ),
    },
    {
        "id": "ecommerce_test_b",
        "name": "SauceDemo",
        "category": "ecommerce",
        "mode": "browser",
        "status": "configured",
        "url": "https://www.saucedemo.com/",
        "description": (
            "Configured read-only Playwright browser check. "
            "Captures page metadata and saves JSON evidence with "
            "a SHA-256 integrity hash. Last tested successfully; "
            "availability is not guaranteed."
        ),
    },
]


def list_connectors():
    """Return copies of connector metadata for API responses."""
    return [connector.copy() for connector in CONNECTORS]


def get_connector_summary():
    """Return counts grouped by connector status."""
    connectors = list_connectors()

    return {
        "total": len(connectors),
        "live": sum(
            connector["status"] == "live"
            for connector in connectors
        ),
        "mock": sum(
            connector["status"] == "mock"
            for connector in connectors
        ),
        "configured": sum(
            connector["status"] == "configured"
            for connector in connectors
        ),
        "not_configured": sum(
            connector["status"] == "not_configured"
            for connector in connectors
        ),
    }
