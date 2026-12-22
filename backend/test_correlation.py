
from agents.correlation_agent import run_correlation

test_evidence = [
    {
        "evidence_id": 6,
        "extracted_data": {
            "emails": ["test@example.com"],
            "urls": ["https://example.com"],
            "ip_addresses": ["192.168.1.10"],
        },
    },
    {
        "evidence_id": 7,
        "extracted_data": {
            "emails": ["test@example.com"],
            "urls": ["https://another-example.com"],
            "ip_addresses": ["192.168.1.10"],
        },
    },
]

result = run_correlation(test_evidence)

print("Correlation Agent Status:", result["status"])
print("Correlations Found:")

for correlation in result["correlations"]:
    print(correlation)
