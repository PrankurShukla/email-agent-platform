"""
Validation Node — runs after all agents complete.
Validates extracted data, normalises fields, and collects errors before DB save.
"""
from datetime import datetime
from typing import Any

import structlog
from dateutil import parser as dateparser

from app.agents.state import EmailAgentState

log = structlog.get_logger(__name__)


def _safe_parse_dt(value: Any) -> str | None:
    """Parse a datetime string, returning None on failure."""
    if not value:
        return None
    try:
        if isinstance(value, str):
            return dateparser.parse(value).isoformat()
        return None
    except Exception:
        return None


def validation_node(state: EmailAgentState) -> EmailAgentState:
    """
    LangGraph node: validate and normalise agent outputs.
    """
    errors: list[str] = list(state.get("validation_errors", []))

    # ── Tasks ──
    valid_tasks = []
    for t in state.get("tasks", []):
        if not t.get("title"):
            errors.append("Task missing title — skipped")
            continue
        valid_tasks.append({
            "title": str(t["title"])[:500],
            "description": t.get("description"),
            "deadline": _safe_parse_dt(t.get("deadline")),
            "priority": t.get("priority", "medium") if t.get("priority") in ("high", "medium", "low") else "medium",
        })

    # ── Meeting ──
    meeting = state.get("meeting")
    if meeting:
        if not meeting.get("title"):
            errors.append("Meeting missing title — cleared")
            meeting = None
        else:
            meeting = {
                **meeting,
                "start_time": _safe_parse_dt(meeting.get("start_time")),
                "end_time": _safe_parse_dt(meeting.get("end_time")),
                "attendees": meeting.get("attendees") or [],
            }

    # ── Priority ──
    priority = state.get("priority", "medium")
    if priority not in ("high", "medium", "low"):
        priority = "medium"

    # ── Summary ──
    summary = state.get("summary")
    if summary and len(summary) > 4000:
        summary = summary[:4000]

    log.info(
        "validation_node_done",
        email_id=state["email_id"],
        tasks=len(valid_tasks),
        meeting=meeting is not None,
        errors=len(errors),
    )

    return {
        **state,
        "tasks": valid_tasks,
        "meeting": meeting,
        "priority": priority,
        "summary": summary,
        "validation_errors": errors,
    }