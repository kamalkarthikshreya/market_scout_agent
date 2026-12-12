"""LangGraph workflow construction."""

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from talent_market_scout.nodes import (
    analyse_node,
    broaden_search_node,
    clarification_node,
    intake_node,
    report_node,
    route_after_clarification,
    route_after_intake,
    route_after_search,
    search_node,
    search_plan_node,
)
from talent_market_scout.state import ScoutState


def build_graph(llm: BaseChatModel | None = None):
    """Build and compile the scout graph with in-memory checkpointing."""
    workflow = StateGraph(ScoutState)
    workflow.add_node("intake", intake_node)
    workflow.add_node("clarify", clarification_node)
    workflow.add_node("plan", search_plan_node)
    workflow.add_node("search", lambda state: search_node(state, llm))
    workflow.add_node("broaden", broaden_search_node)
    workflow.add_node("analyse", analyse_node)
    workflow.add_node("report", lambda state: report_node(state, llm))
    workflow.add_edge(START, "intake")
    workflow.add_conditional_edges("intake", route_after_intake, {"clarify": "clarify", "plan": "plan"})
    workflow.add_conditional_edges(
        "clarify",
        route_after_clarification,
        {"clarify": "clarify", "plan": "plan"},
    )
    workflow.add_edge("plan", "search")
    workflow.add_conditional_edges(
        "search",
        route_after_search,
        {"retry": "broaden", "analyse": "analyse"},
    )
    workflow.add_edge("broaden", "search")
    workflow.add_edge("analyse", "report")
    workflow.add_edge("report", END)
    return workflow.compile(checkpointer=MemorySaver())
