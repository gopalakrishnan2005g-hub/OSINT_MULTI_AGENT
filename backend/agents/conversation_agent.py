
from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class ConversationState(TypedDict):
    user_message: str
    intent: str
    response: str
    status: str


def understand_request(state: ConversationState) -> dict:
    """Classify the user's request using simple rule-based logic."""

    message = state["user_message"].lower().strip()

    if any(word in message for word in (
        "report", "generate report", "export report"
    )):
        intent = "generate_report"
        response = (
            "The request is related to generating an investigation report. "
            "An investigation ID is required to retrieve the report."
        )

    elif any(word in message for word in (
        "correlate", "correlation", "shared indicator"
    )):
        intent = "correlate_evidence"
        response = (
            "The request is related to correlating evidence. "
            "An investigation ID is required."
        )

    elif any(word in message for word in (
        "extract", "email address", "ip address", "url"
    )):
        intent = "extract_information"
        response = (
            "The request is related to extracting indicators from evidence. "
            "An evidence ID is required."
        )

    elif any(word in message for word in (
        "evidence", "collect evidence"
    )):
        intent = "manage_evidence"
        response = (
            "The request is related to investigation evidence. "
            "An investigation ID is required to list its evidence."
        )

    elif any(word in message for word in (
        "investigation", "case"
    )):
        intent = "manage_investigation"
        response = (
            "The request is related to an investigation. "
            "Please specify whether you want to create, view, or update it."
        )

    else:
        intent = "general"
        response = (
            "Please specify whether you want to manage an investigation, "
            "inspect evidence, extract indicators, correlate evidence, "
            "or generate a report."
        )

    return {
        "intent": intent,
        "response": response,
        "status": "completed",
    }


graph_builder = StateGraph(ConversationState)

graph_builder.add_node("understand_request", understand_request)
graph_builder.add_edge(START, "understand_request")
graph_builder.add_edge("understand_request", END)

conversation_graph = graph_builder.compile()


def run_conversation(user_message: str) -> dict:
    """Interpret a user message and return a structured response."""

    result = conversation_graph.invoke({
        "user_message": user_message,
        "intent": "",
        "response": "",
        "status": "started",
    })

    return {
        "status": result["status"],
        "intent": result["intent"],
        "response": result["response"],
    }
