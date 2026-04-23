"""
Router Agent — classifies the email and determines which downstream agents
should process it. Uses a structured JSON response for deterministic routing.
"""
import structlog

from app.agents.state import EmailAgentState
from app.agents.llm import call_llm_with_retry, parse_json_response

log = structlog.get_logger(__name__)

ROUTER_SYSTEM = """
You are an email classification router for an AI email automation system.

Analyze the email and return a JSON object with exactly this schema:
{
  "route": "<one of: task | meeting | summary | all>",
  "reasoning": "<one sentence>"
}

Routing rules:
- "task"    → email contains action items, to-dos, requests, or follow-ups
- "meeting" → email is a meeting invitation or scheduling request
- "summary" → email is a newsletter, announcement, or FYI with no clear action
- "all"     → email contains multiple types (action + meeting, etc.)

Return ONLY valid JSON, no markdown, no extra text.
"""


def router_node(state: EmailAgentState) -> EmailAgentState:
    """
    LangGraph node: classify the email and set state["route"].
    """
    log.info("router_node_start", email_id=state["email_id"], subject=state["subject"])

    user_prompt = f"""
Sender: {state["sender"]}
Subject: {state["subject"]}

Email body:
{state["email_content"][:3000]}
"""

    try:
        raw = call_llm_with_retry(
            system_prompt=ROUTER_SYSTEM,
            user_prompt=user_prompt,
            agent_name="router",
        )
        result = parse_json_response(raw)
        route = result.get("route", "summary")

        log.info(
            "router_node_decision",
            email_id=state["email_id"],
            route=route,
            reasoning=result.get("reasoning"),
        )

        return {
            **state,
            "route": route,
            "agent_logs": state.get("agent_logs", []) + [
                {"agent": "router", "route": route, "reasoning": result.get("reasoning")}
            ],
        }

    except Exception as e:
        log.error("router_node_error", email_id=state["email_id"], error=str(e))
        return {
            **state,
            "route": "summary",   # fallback
            "processing_errors": state.get("processing_errors", []) + [f"Router error: {e}"],
        }


def route_condition(state: EmailAgentState) -> list[str]:
    """
    LangGraph conditional edge function.
    Returns the list of next nodes to execute based on the route.
    """
    route = state.get("route", "summary")
    route_map = {
        "task": ["task_agent"],
        "meeting": ["meeting_agent"],
        "summary": ["summary_agent"],
        "all": ["task_agent", "meeting_agent", "summary_agent"],
    }
    return route_map.get(route, ["summary_agent"])