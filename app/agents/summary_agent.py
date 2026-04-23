"""
Summary Agent — generates a concise summary of the email along with
key points, sentiment, and priority classification.
"""
import structlog

from app.agents.state import EmailAgentState
from app.agents.llm import call_llm_with_retry, parse_json_response

log = structlog.get_logger(__name__)

SUMMARY_SYSTEM = """
You are an expert at summarizing emails concisely and accurately.

Analyze the email and return a JSON object with this exact schema:
{
  "summary": "<2-4 sentence summary of the email>",
  "key_points": ["<point 1>", "<point 2>", ...],
  "priority": "<high | medium | low>",
  "sentiment": "<positive | neutral | negative>"
}

Rules for priority:
- high: urgent, requires immediate attention, legal/financial/security matters
- medium: requires response within a few days, standard business communication
- low: newsletters, FYI, no action required

Rules for key_points: extract 2-5 bullet points of the most important information.

Return ONLY valid JSON, no markdown, no extra text.
"""


def summary_agent_node(state: EmailAgentState) -> EmailAgentState:
    """
    LangGraph node: generate email summary, key points, priority, and sentiment.
    """
    log.info("summary_agent_start", email_id=state["email_id"])

    user_prompt = f"""
Sender: {state["sender"]}
Subject: {state["subject"]}

Email body:
{state["email_content"][:4000]}
"""

    try:
        raw = call_llm_with_retry(
            system_prompt=SUMMARY_SYSTEM,
            user_prompt=user_prompt,
            agent_name="summary_agent",
        )
        result = parse_json_response(raw)

        log.info(
            "summary_agent_done",
            email_id=state["email_id"],
            priority=result.get("priority"),
            sentiment=result.get("sentiment"),
        )

        return {
            **state,
            "summary": result.get("summary"),
            "key_points": result.get("key_points", []),
            "priority": result.get("priority", "medium"),
            "sentiment": result.get("sentiment", "neutral"),
            "agent_logs": state.get("agent_logs", []) + [
                {
                    "agent": "summary_agent",
                    "priority": result.get("priority"),
                    "sentiment": result.get("sentiment"),
                }
            ],
        }

    except Exception as e:
        log.error("summary_agent_error", email_id=state["email_id"], error=str(e))
        return {
            **state,
            "summary": None,
            "priority": "medium",
            "sentiment": "neutral",
            "processing_errors": state.get("processing_errors", []) + [f"Summary agent error: {e}"],
        }