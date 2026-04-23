"""
Pydantic schemas for API request/response validation.
"""
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


# ── Auth ────────────────────────────────────────────────────────────────────

class GoogleAuthRequest(BaseModel):
    code: str
    state: Optional[str] = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    name: Optional[str] = None


# ── Process emails ──────────────────────────────────────────────────────────

class ProcessEmailsRequest(BaseModel):
    max_results: int = Field(default=20, ge=1, le=100)


class ProcessEmailsResponse(BaseModel):
    queued_count: int
    email_ids: list[str]


# ── Tasks ────────────────────────────────────────────────────────────────────

class TaskResponse(BaseModel):
    id: str
    email_id: str
    title: str
    description: Optional[str]
    deadline: Optional[datetime]
    priority: str
    completed: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ── Summaries ────────────────────────────────────────────────────────────────

class SummaryResponse(BaseModel):
    id: str
    email_id: str
    summary_text: str
    priority: str
    key_points: Optional[list[str]]
    sentiment: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# ── Meetings ─────────────────────────────────────────────────────────────────

class MeetingResponse(BaseModel):
    id: str
    email_id: str
    title: str
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    location: Optional[str]
    organizer: Optional[str]
    attendees: Optional[list[str]]
    meeting_link: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# ── Emails ───────────────────────────────────────────────────────────────────

class EmailResponse(BaseModel):
    id: str
    gmail_message_id: str
    sender: Optional[str]
    subject: Optional[str]
    processed: bool
    route: Optional[str]
    received_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


# ── Dashboard ────────────────────────────────────────────────────────────────

class DashboardStats(BaseModel):
    total_emails: int
    processed_emails: int
    total_tasks: int
    pending_tasks: int
    total_meetings: int
    high_priority_emails: int


class DashboardResponse(BaseModel):
    stats: DashboardStats
    recent_emails: list[EmailResponse]
    recent_tasks: list[TaskResponse]
    upcoming_meetings: list[MeetingResponse]
    recent_summaries: list[SummaryResponse]