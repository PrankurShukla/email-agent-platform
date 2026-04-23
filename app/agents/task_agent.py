"""
Task Extraction Agent — identifies actionable tasks, deadlines, and priorities
from email content. Returns a normalized list of TaskItem objects.
"""
import structlog

from app.agents.state import EmailAgentState, TaskItem
from app.agents.llm import call_llm_with_retry, parse_json_response

log = structlog.get_logger(__name__)

TASK_SYSTEM = """
You are an expert at extracting actionable tasks from emails.

Analyze the email and return a JSON object with this exact schema:
{
  "tasks": [
    {
      "title": "<short imperative task title, max 80 chars>",
      "description": "<optional details>",
      "deadline": "<ISO-8601 datetime string or null>",
      "priority": "<high | medium | low>"
    }
  ]
}

Rules:
- Only include real actionable items (things the recipient must DO)
- Normalize titles to imperative form: "Review the proposal" not "You need to review..."
- If no explicit deadline, infer from context (e.g., "by EOD" → today 17:00) or set null
- Determine priority from urgency language: "ASAP", "urgent", "deadline" → high
- Return an empty list if no tasks found
- Return ONLY valid JSON, no markdown, no extra text.
"""


def task_agent_node(state: EmailAgentState) -> EmailAgentState:
    """
    LangGraph node: extract tasks from the email.
    """
    log.info("task_agent_start", email_id=state["email_id"])

    user_prompt = f"""
Sender: {state["sender"]}
Subject: {state["subject"]}

Email body:
{state["email_content"][:4000]}
"""

    try:
        raw = call_llm_with_retry(
            system_prompt=TASK_SYSTEM,
            user_prompt=user_prompt,
            agent_name="task_agent",
        )
        result = parse_json_response(raw)
        tasks: list[TaskItem] = result.get("tasks", [])

        log.info("task_agent_done", email_id=state["email_id"], task_count=len(tasks))

        return {
            **state,
            "tasks": tasks,
            "agent_logs": state.get("agent_logs", []) + [
                {"agent": "task_agent", "tasks_found": len(tasks)}
            ],
        }

    except Exception as e:
        log.error("task_agent_error", email_id=state["email_id"], error=str(e))
        return {
            **state,
            "tasks": [],
            "processing_errors": state.get("processing_errors", []) + [f"Task agent error: {e}"],
        }