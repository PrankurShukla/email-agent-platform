"""
Email processing API endpoints.
"""
import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.api.schemas import (
    DashboardResponse,
    DashboardStats,
    EmailResponse,
    MeetingResponse,
    ProcessEmailsRequest,
    ProcessEmailsResponse,
    SummaryResponse,
    TaskResponse,
)
from app.db.database import get_db
from app.db.models import Email, Meeting, Summary, Task, User
from app.services.email_service import ingest_emails_for_user

router = APIRouter(tags=["emails"])
log = structlog.get_logger(__name__)


@router.post("/process-emails", response_model=ProcessEmailsResponse)
async def process_emails(
    body: ProcessEmailsRequest = ProcessEmailsRequest(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Fetch new emails from Gmail and queue them for AI processing.
    """
    if not current_user.refresh_token:
        raise HTTPException(
            status_code=400,
            detail="No Gmail refresh token. Please re-authenticate.",
        )

    queued = await ingest_emails_for_user(current_user, db, max_results=body.max_results)
    log.info("process_emails_endpoint", user_id=current_user.id, queued=len(queued))
    return ProcessEmailsResponse(queued_count=len(queued), email_ids=queued)


@router.get("/tasks", response_model=list[TaskResponse])
async def get_tasks(
    completed: bool | None = None,
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return tasks extracted for the current user."""
    query = select(Task).where(Task.user_id == current_user.id)
    if completed is not None:
        query = query.where(Task.completed == completed)
    query = query.order_by(Task.created_at.desc()).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/summaries", response_model=list[SummaryResponse])
async def get_summaries(
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return email summaries for the current user."""
    query = (
        select(Summary)
        .where(Summary.user_id == current_user.id)
        .order_by(Summary.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/meetings", response_model=list[MeetingResponse])
async def get_meetings(
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return detected meetings for the current user."""
    query = (
        select(Meeting)
        .where(Meeting.user_id == current_user.id)
        .order_by(Meeting.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Aggregated dashboard data for the current user."""
    uid = current_user.id

    total_emails = (await db.execute(
        select(func.count()).select_from(Email).where(Email.user_id == uid)
    )).scalar_one()

    processed_emails = (await db.execute(
        select(func.count()).select_from(Email).where(Email.user_id == uid, Email.processed == True)
    )).scalar_one()

    total_tasks = (await db.execute(
        select(func.count()).select_from(Task).where(Task.user_id == uid)
    )).scalar_one()

    pending_tasks = (await db.execute(
        select(func.count()).select_from(Task).where(Task.user_id == uid, Task.completed == False)
    )).scalar_one()

    total_meetings = (await db.execute(
        select(func.count()).select_from(Meeting).where(Meeting.user_id == uid)
    )).scalar_one()

    high_priority = (await db.execute(
        select(func.count()).select_from(Summary).where(
            Summary.user_id == uid, Summary.priority == "high"
        )
    )).scalar_one()

    recent_emails_res = await db.execute(
        select(Email).where(Email.user_id == uid).order_by(Email.created_at.desc()).limit(10)
    )
    recent_tasks_res = await db.execute(
        select(Task).where(Task.user_id == uid).order_by(Task.created_at.desc()).limit(5)
    )
    upcoming_meetings_res = await db.execute(
        select(Meeting).where(Meeting.user_id == uid).order_by(Meeting.created_at.desc()).limit(5)
    )
    recent_summaries_res = await db.execute(
        select(Summary).where(Summary.user_id == uid).order_by(Summary.created_at.desc()).limit(5)
    )

    return DashboardResponse(
        stats=DashboardStats(
            total_emails=total_emails,
            processed_emails=processed_emails,
            total_tasks=total_tasks,
            pending_tasks=pending_tasks,
            total_meetings=total_meetings,
            high_priority_emails=high_priority,
        ),
        recent_emails=recent_emails_res.scalars().all(),
        recent_tasks=recent_tasks_res.scalars().all(),
        upcoming_meetings=upcoming_meetings_res.scalars().all(),
        recent_summaries=recent_summaries_res.scalars().all(),
    )