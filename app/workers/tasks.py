"""
Celery tasks for asynchronous email processing.
"""
import structlog
from celery import Task

from app.workers.celery_app import celery_app
from app.agents.graph import email_processing_graph
from app.agents.state import EmailAgentState

log = structlog.get_logger(__name__)


class BaseEmailTask(Task):
    """Base task with structured logging."""
    abstract = True

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        log.error(
            "celery_task_failed",
            task_id=task_id,
            task_name=self.name,
            error=str(exc),
        )

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        log.warning(
            "celery_task_retry",
            task_id=task_id,
            task_name=self.name,
            error=str(exc),
        )


@celery_app.task(
    bind=True,
    base=BaseEmailTask,
    name="app.workers.tasks.process_email_task",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def process_email_task(
    self,
    user_id: str,
    email_id: str,
    gmail_message_id: str,
    sender: str,
    subject: str,
    email_content: str,
) -> dict:
    """
    Process a single email through the full LangGraph agent pipeline.
    """
    log.info(
        "process_email_task_start",
        task_id=self.request.id,
        user_id=user_id,
        email_id=email_id,
        subject=subject,
    )

    initial_state: EmailAgentState = {
        "user_id": user_id,
        "email_id": email_id,
        "gmail_message_id": gmail_message_id,
        "sender": sender,
        "subject": subject,
        "email_content": email_content,
        "route": None,
        "tasks": [],
        "meeting": None,
        "summary": None,
        "key_points": None,
        "priority": None,
        "sentiment": None,
        "validation_errors": [],
        "processing_errors": [],
        "agent_logs": [],
    }

    final_state = email_processing_graph.invoke(initial_state)

    log.info(
        "process_email_task_done",
        email_id=email_id,
        route=final_state.get("route"),
        tasks=len(final_state.get("tasks", [])),
        meeting=final_state.get("meeting") is not None,
        errors=len(final_state.get("processing_errors", [])),
    )

    return {
        "email_id": email_id,
        "route": final_state.get("route"),
        "tasks_count": len(final_state.get("tasks", [])),
        "meeting_found": final_state.get("meeting") is not None,
        "summary_generated": final_state.get("summary") is not None,
    }


@celery_app.task(
    bind=True,
    base=BaseEmailTask,
    name="app.workers.tasks.poll_all_users_emails",
)
def poll_all_users_emails(self) -> dict:
    """
    Celery Beat periodic task — fetches new emails for all active users.
    Runs in sync context; uses sync DB session.
    """
    from app.db.database import get_sync_db
    from app.db.models import User
    from app.services.gmail_service import fetch_recent_emails
    from app.workers.tasks import process_email_task
    from app.db.models import Email

    db = get_sync_db()
    total_queued = 0
    try:
        users = db.query(User).filter(User.refresh_token.isnot(None)).all()
        log.info("poll_all_users_start", user_count=len(users))

        for user in users:
            try:
                emails_data = fetch_recent_emails(
                    access_token=user.access_token,
                    refresh_token=user.refresh_token,
                    max_results=10,
                )
                for data in emails_data:
                    # Check duplicate
                    exists = (
                        db.query(Email)
                        .filter_by(user_id=user.id, gmail_message_id=data["gmail_message_id"])
                        .first()
                    )
                    if exists:
                        continue

                    email_record = Email(
                        user_id=user.id,
                        gmail_message_id=data["gmail_message_id"],
                        gmail_thread_id=data.get("thread_id"),
                        sender=data["sender"],
                        subject=data["subject"],
                        body=data["body"],
                        received_at=data.get("received_at"),
                        processed=False,
                    )
                    db.add(email_record)
                    db.flush()

                    process_email_task.delay(
                        user_id=user.id,
                        email_id=email_record.id,
                        gmail_message_id=data["gmail_message_id"],
                        sender=data["sender"],
                        subject=data["subject"],
                        email_content=data["body"],
                    )
                    total_queued += 1

                db.commit()
            except Exception as e:
                log.warning("poll_user_error", user_id=user.id, error=str(e))
                db.rollback()

    finally:
        db.close()

    log.info("poll_all_users_done", total_queued=total_queued)
    return {"total_queued": total_queued}