
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class ExtractionState(TypedDict):
    raw_content: str
    extracted_data: dict
    status: str


def extract_information(state: ExtractionState) -> dict:
    """Extract basic indicators from evidence text."""

    content = state["raw_content"]

    # Extract email addresses
    emails = re.findall(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        content,
    )

    # Extract web URLs
    urls = re.findall(r"https?://[^\s<>\"']+", content)
    urls = [url.rstrip(".,;:!?)]}") for url in urls]

    # Extract IPv4 addresses
    ip_candidates = re.findall(
        r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
        content,
    )

    valid_ips = [
        ip for ip in ip_candidates
        if all(0 <= int(part) <= 255 for part in ip.split("."))
    ]

    extracted_data = {
        "emails": sorted(set(emails)),
        "urls": sorted(set(urls)),
        "ip_addresses": sorted(set(valid_ips)),
        "note": (
            "These are pattern-based matches, not verified identities "
            "or proof of wrongdoing."
        ),
    }

    return {
        "extracted_data": extracted_data,
        "status": "completed",
    }


# Build the LangGraph workflow
graph_builder = StateGraph(ExtractionState)

graph_builder.add_node("extract_information", extract_information)
graph_builder.add_edge(START, "extract_information")
graph_builder.add_edge("extract_information", END)

extraction_graph = graph_builder.compile()


def run_extraction(raw_content: str) -> dict:
    """Run the extraction workflow on supplied evidence text."""

    result = extraction_graph.invoke(
        {
            "raw_content": raw_content,
            "extracted_data": {},
            "status": "started",
        }
    )

    return {
        "status": result["status"],
        "extracted_data": result["extracted_data"],
    }
