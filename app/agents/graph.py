"""
LangGraph Email Processing Graph.

Graph topology:

  START
    ↓
  router_node
    ↓ (conditional edges)
  ├─ task_agent_node
  ├─ meeting_agent_node
  └─ summary_agent_node
    ↓ (all fan-in to)
  validation_node
    ↓
  db_save_node
    ↓
  END
"""
from langgraph.graph import StateGraph, START, END

from app.agents.state import EmailAgentState
from app.agents.router_agent import router_node, route_condition
from app.agents.task_agent import task_agent_node
from app.agents.meeting_agent import meeting_agent_node
from app.agents.summary_agent import summary_agent_node
from app.agents.validation_node import validation_node
from app.agents.db_save_node import db_save_node


def build_email_graph() -> StateGraph:
    """Construct and compile the email processing LangGraph."""
    graph = StateGraph(EmailAgentState)

    # ── Register nodes ──
    graph.add_node("router_node", router_node)
    graph.add_node("task_agent", task_agent_node)
    graph.add_node("meeting_agent", meeting_agent_node)
    graph.add_node("summary_agent", summary_agent_node)
    graph.add_node("validation_node", validation_node)
    graph.add_node("db_save_node", db_save_node)

    # ── Entry point ──
    graph.add_edge(START, "router_node")

    # ── Conditional routing after router ──
    graph.add_conditional_edges(
        "router_node",
        route_condition,
        {
            "task_agent": "task_agent",
            "meeting_agent": "meeting_agent",
            "summary_agent": "summary_agent",
        },
    )

    # ── All agents fan-in to validation ──
    graph.add_edge("task_agent", "validation_node")
    graph.add_edge("meeting_agent", "validation_node")
    graph.add_edge("summary_agent", "validation_node")

    # ── Validation → DB save → END ──
    graph.add_edge("validation_node", "db_save_node")
    graph.add_edge("db_save_node", END)

    return graph.compile()


# Module-level compiled graph (singleton for the worker process)
email_processing_graph = build_email_graph()