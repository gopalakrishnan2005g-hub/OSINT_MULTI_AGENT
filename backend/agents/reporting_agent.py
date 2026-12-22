
import json
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph


class ReportingState(TypedDict):
    investigation: dict[str, Any]
    evidence_records: list[dict[str, Any]]
    correlations: list[dict[str, Any]]
    report: dict[str, Any]
    status: str


def generate_report(state: ReportingState) -> dict:
    """Generate a structured investigation report."""

    investigation = state["investigation"]
    evidence_records = state["evidence_records"]
    correlations = state["correlations"]

    evidence_summaries = []

    for evidence in evidence_records:
        evidence_summaries.append({
            "evidence_id": evidence.get("evidence_id"),
            "source_name": evidence.get("source_name", "Unknown"),
            "source_url": evidence.get("source_url"),
            "evidence_type": evidence.get("evidence_type", "Unknown"),
            "extracted_data": evidence.get("extracted_data", {}),
        })

    report = {
        "report_title": (
            f"Investigation Report - "
            f"{investigation.get('title', 'Untitled Investigation')}"
        ),
        "investigation": {
            "investigation_id": investigation.get("id"),
            "title": investigation.get("title"),
            "description": investigation.get("description"),
            "status": investigation.get("status"),
        },
        "summary": {
            "total_evidence_records": len(evidence_records),
            "total_shared_indicators": len(correlations),
        },
        "evidence_summaries": evidence_summaries,
        "correlations": correlations,
        "limitations": [
            "Extracted indicators require human verification.",
            "A shared indicator does not prove a shared identity.",
            "A correlation is a lead for further investigation, not proof of wrongdoing.",
            "Conclusions should be traceable to the referenced evidence records.",
        ],
        "status": "completed",
    }

    return {"report": report, "status": "completed"}


graph_builder = StateGraph(ReportingState)

graph_builder.add_node("generate_report", generate_report)
graph_builder.add_edge(START, "generate_report")
graph_builder.add_edge("generate_report", END)

reporting_graph = graph_builder.compile()


def run_reporting(
    investigation: dict,
    evidence_records: list[dict],
    correlations: list[dict],
) -> dict:
    """Run the reporting agent and return its structured report."""

    result = reporting_graph.invoke({
        "investigation": investigation,
        "evidence_records": evidence_records,
        "correlations": correlations,
        "report": {},
        "status": "started",
    })

    return {
        "status": result["status"],
        "report": result["report"],
        "json_report": json.dumps(
            result["report"],
            indent=2,
            ensure_ascii=False,
        ),
    }
