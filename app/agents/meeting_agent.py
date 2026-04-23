"""
Meeting Detection Agent — identifies meeting invitations, extracts structured
meeting metadata, and optionally creates Google Calendar events.
"""
import structlog

from app.agents.state import EmailAgentState, MeetingItem
from app.agents.llm import call_llm_with_retry, parse_json_response

log = structlog.get_logger(__name__)

MEETING_SYSTEM = """
You are an expert at extracting meeting information from emails.

Analyze the email and return a JSON object with this exact schema:
{
  "is_meeting": <true | false>,
  "meeting": {
    "title": "<meeting title>",
    "start_time": "<ISO-8601 datetime or null>",
    "end_time": "<ISO-8601 datetime or null>",
    "location": "<physical address or room name or null>",
    "organizer": "<name or email of organizer or null>",
    "attendees": ["<email or name>"],
    "meeting_link": "<Zoom/Meet/Teams URL or null>"
  }
}

If there is no meeting, set is_meeting to false and meeting to null.
Return ONLY valid JSON, no markdown, no extra text.
"""


def meeting_agent_node(state: EmailAgentState) -> EmailAgentState:
    """
    LangGraph node: detect and extract meeting information.
    """
    log.info("meeting_agent_start", email_id=state["email_id"])

    user_prompt = f"""
Sender: {state["sender"]}
Subject: {state["subject"]}

Email body:
{state["email_content"][:4000]}
"""

    try:
        raw = call_llm_with_retry(
            system_prompt=MEETING_SYSTEM,
            user_prompt=user_prompt,
            agent_name="meeting_agent",
        )
        result = parse_json_response(raw)
        meeting: MeetingItem | None = result.get("meeting") if result.get("is_meeting") else None

        log.info(
            "meeting_agent_done",
            email_id=state["email_id"],
            meeting_found=meeting is not None,
        )

        return {
            **state,
            "meeting": meeting,
            "agent_logs": state.get("agent_logs", []) + [
                {"agent": "meeting_agent", "meeting_found": meeting is not None}
            ],
        }

    except Exception as e:
        log.error("meeting_agent_error", email_id=state["email_id"], error=str(e))
        return {
            **state,
            "meeting": None,
            "processing_errors": state.get("processing_errors", []) + [f"Meeting agent error: {e}"],
        }