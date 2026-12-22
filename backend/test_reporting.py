
from agents.reporting_agent import run_reporting

investigation = {
    "id": 5,
    "title": "Authorized Test Investigation",
    "description": "Testing the reporting agent.",
    "status": "open",
}

evidence_records = [
    {
        "evidence_id": 6,
        "source_name": "Authorized Extraction Test",
        "source_url": "https://example.com",
        "evidence_type": "text",
        "extracted_data": {
            "emails": ["test@example.com"],
            "urls": ["https://example.com"],
            "ip_addresses": ["192.168.1.10"],
        },
    },
    {
        "evidence_id": 7,
        "source_name": "Second Authorized Test",
        "source_url": "https://example.org",
        "evidence_type": "text",
        "extracted_data": {
            "emails": ["test@example.com"],
            "urls": ["https://example.org"],
            "ip_addresses": [],
        },
    },
]

correlations = [
    {
        "indicator_type": "emails",
        "indicator": "test@example.com",
        "evidence_ids": [6, 7],
        "evidence_count": 2,
        "interpretation": (
            "Shared indicator found; human review is required."
        ),
    }
]

result = run_reporting(
    investigation,
    evidence_records,
    correlations,
)

print("Reporting Agent Status:", result["status"])
print("\nGenerated Report:")
print(result["json_report"])
