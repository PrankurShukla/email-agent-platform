"""
Database Save Node — persists all agent results to PostgreSQL.
Uses synchronous SQLAlchemy (safe for Celery workers).
"""
from datetime import datetime
from typing import Any

import structlog
from dateutil import parser as dateparser

from app.agents.state import EmailAgentState
from app.db.database import get_sync_db
from app.db.models import Email, Task, Meeting, Summary

log = structlog.get_logger(__name__)


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        if isinstance(value, str):
            return dateparser.parse(value)
        if isinstance(value, datetime):
            return value
    except Exception:
        pass
    return None


def db_save_node(state: EmailAgentState) -> EmailAgentState:
    """
    LangGraph node: save all extracted data to PostgreSQL.
    Uses idempotency check on gmail_message_id to prevent duplicates.
    """
    db = get_sync_db()
    try:
        # ── Idempotency check ──
        existing = (
            db.query(Email)
            .filter_by(
                user_id=state["user_id"],
                gmail_message_id=state["gmail_message_id"],
                processed=True,
            )
            .first()
        )
        if existing:
            log.info("db_save_skipped_duplicate", gmail_message_id=state["gmail_message_id"])
            return {**state, "agent_logs": state.get("agent_logs", []) + [{"db": "skipped_duplicate"}]}

        # ── Update email record ──
        email_record = db.query(Email).filter_by(id=state["email_id"]).first()
        if email_record:
            email_record.processed = True
            email_record.route = state.get("route")
            if state.get("processing_errors"):
                email_record.processing_error = "; ".join(state["processing_errors"])

        # ── Save tasks ──
        for task_data in state.get("tasks", []):
            task = Task(
                user_id=state["user_id"],
                email_id=state["email_id"],
                title=task_data["title"],
                description=task_data.get("description"),
                deadline=_parse_dt(task_data.get("deadline")),
                priority=task_data.get("priority", "medium"),
            )
            db.add(task)

        # ── Save meeting ──
        meeting_data = state.get("meeting")
        if meeting_data:
            meeting = Meeting(
                user_id=state["user_id"],
                email_id=state["email_id"],
                title=meeting_data["title"],
                start_time=_parse_dt(meeting_data.get("start_time")),
                end_time=_parse_dt(meeting_data.get("end_time")),
                location=meeting_data.get("location"),
                organizer=meeting_data.get("organizer"),
                attendees=meeting_data.get("attendees", []),
                meeting_link=meeting_data.get("meeting_link"),
            )
            db.add(meeting)

        # ── Save summary ──
        if state.get("summary"):
            summary = Summary(
                user_id=state["user_id"],
                email_id=state["email_id"],
                summary_text=state["summary"],
                priority=state.get("priority", "medium"),
                key_points=state.get("key_points", []),
                sentiment=state.get("sentiment", "neutral"),
            )
            db.add(summary)

        db.commit()
        log.info(
            "db_save_done",
            email_id=state["email_id"],
            tasks_saved=len(state.get("tasks", [])),
            meeting_saved=state.get("meeting") is not None,
            summary_saved=state.get("summary") is not None,
        )

    except Exception as e:
        db.rollback()
        log.error("db_save_error", email_id=state["email_id"], error=str(e))
        return {
            **state,
            "processing_errors": state.get("processing_errors", []) + [f"DB save error: {e}"],
        }
    finally:
        db.close()

    return {
        **state,
        "agent_logs": state.get("agent_logs", []) + [{"db": "saved"}],
    }