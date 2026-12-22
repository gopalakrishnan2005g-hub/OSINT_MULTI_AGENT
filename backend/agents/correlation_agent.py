
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph


class CorrelationState(TypedDict):
    evidence_records: list[dict[str, Any]]
    correlations: list[dict[str, Any]]
    status: str


def correlate_evidence(state: CorrelationState) -> dict:
    """Find indicators shared by multiple evidence records."""

    indicator_sources: dict[str, dict[str, list[int]]] = {}

    for record in state["evidence_records"]:
        evidence_id = record["evidence_id"]
        extracted_data = record.get("extracted_data", {})

        for indicator_type in ("emails", "urls", "ip_addresses"):
            indicators = extracted_data.get(indicator_type, [])

            for indicator in indicators:
                indicator_sources.setdefault(
                    indicator_type, {}
                ).setdefault(indicator, []).append(evidence_id)

    correlations = []

    for indicator_type, indicators in indicator_sources.items():
        for indicator, evidence_ids in indicators.items():
            unique_ids = sorted(set(evidence_ids))

            if len(unique_ids) > 1:
                correlations.append({
                    "indicator_type": indicator_type,
                    "indicator": indicator,
                    "evidence_ids": unique_ids,
                    "evidence_count": len(unique_ids),
                    "interpretation": (
                        "Shared indicator found. This is a lead for "
                        "further review, not proof of a shared identity."
                    ),
                })

    return {
        "correlations": correlations,
        "status": "completed",
    }


graph_builder = StateGraph(CorrelationState)

graph_builder.add_node("correlate_evidence", correlate_evidence)
graph_builder.add_edge(START, "correlate_evidence")
graph_builder.add_edge("correlate_evidence", END)

correlation_graph = graph_builder.compile()


def run_correlation(evidence_records: list[dict]) -> dict:
    result = correlation_graph.invoke({
        "evidence_records": evidence_records,
        "correlations": [],
        "status": "started",
    })

    return {
        "status": result["status"],
        "correlations": result["correlations"],
    }
