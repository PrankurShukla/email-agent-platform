"""
Email Ingestion Service — fetches emails from Gmail, persists raw records,
and dispatches processing tasks to the Celery queue.
"""
from datetime import datetime, timezone

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Email, User
from app.services.gmail_service import fetch_recent_emails
from sqlalchemy import select

log = structlog.get_logger(__name__)


async def ingest_emails_for_user(
    user: User,
    db: AsyncSession,
    max_results: int = 20,
) -> list[str]:
    """
    1. Fetch unread emails from Gmail.
    2. Deduplicate against the DB.
    3. Insert new Email rows (unprocessed).
    4. Enqueue Celery tasks.

    Returns list of new email IDs queued.
    """
    # Import here to avoid circular imports at module level
    from app.workers.tasks import process_email_task

    emails_data = fetch_recent_emails(
        access_token=user.access_token,
        refresh_token=user.refresh_token,
        max_results=max_results,
    )

    queued_ids: list[str] = []

    for data in emails_data:
        # Idempotency: skip already-seen Gmail message IDs
        existing = await db.execute(
            select(Email).where(
                Email.user_id == user.id,
                Email.gmail_message_id == data["gmail_message_id"],
            )
        )
        if existing.scalar_one_or_none():
            log.debug("email_already_exists", gmail_id=data["gmail_message_id"])
            continue

        # Persist raw email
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
        await db.flush()  # get the generated id

        # Enqueue async processing
        process_email_task.delay(
            user_id=user.id,
            email_id=email_record.id,
            gmail_message_id=data["gmail_message_id"],
            sender=data["sender"],
            subject=data["subject"],
            email_content=data["body"],
        )

        queued_ids.append(email_record.id)
        log.info("email_queued", email_id=email_record.id, subject=data["subject"])

    await db.commit()
    return queued_ids