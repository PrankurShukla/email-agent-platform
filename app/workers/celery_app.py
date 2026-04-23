"""
Celery application configuration.
Workers process email AI agent pipelines asynchronously.
"""
from celery import Celery
from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "email_agent",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,             # Only ack after completion (at-least-once delivery)
    worker_prefetch_multiplier=1,    # One task at a time per worker (LLM calls are slow)
    task_soft_time_limit=120,        # 2 min soft limit
    task_time_limit=180,             # 3 min hard limit
    task_default_retry_delay=30,
    task_max_retries=3,
    result_expires=86400,            # Keep results for 24 hours
    beat_schedule={
        # Periodic email polling — every 5 minutes for all users
        "poll-emails-every-5-minutes": {
            "task": "app.workers.tasks.poll_all_users_emails",
            "schedule": 300.0,
        },
    },
)