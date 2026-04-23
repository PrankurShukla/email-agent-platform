"""
SQLAlchemy ORM models for the Email Agent Platform.
Multi-tenant: every record is scoped to a user_id.
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Enum, ForeignKey,
    String, Text, func, text
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def gen_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    google_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(255))
    picture: Mapped[Optional[str]] = mapped_column(String(512))

    # OAuth tokens (stored encrypted in production)
    access_token: Mapped[Optional[str]] = mapped_column(Text)
    refresh_token: Mapped[Optional[str]] = mapped_column(Text)
    token_expiry: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    emails: Mapped[list["Email"]] = relationship("Email", back_populates="user")
    tasks: Mapped[list["Task"]] = relationship("Task", back_populates="user")
    meetings: Mapped[list["Meeting"]] = relationship("Meeting", back_populates="user")
    summaries: Mapped[list["Summary"]] = relationship("Summary", back_populates="user")


class Email(Base):
    __tablename__ = "emails"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    gmail_message_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    gmail_thread_id: Mapped[Optional[str]] = mapped_column(String(255))

    sender: Mapped[Optional[str]] = mapped_column(String(512))
    subject: Mapped[Optional[str]] = mapped_column(String(1024))
    body: Mapped[Optional[str]] = mapped_column(Text)
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Processing state
    processed: Mapped[bool] = mapped_column(Boolean, default=False)
    processing_error: Mapped[Optional[str]] = mapped_column(Text)
    route: Mapped[Optional[str]] = mapped_column(String(64))   # task | meeting | summary | all

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="emails")
    tasks: Mapped[list["Task"]] = relationship("Task", back_populates="email")
    meetings: Mapped[list["Meeting"]] = relationship("Meeting", back_populates="email")
    summaries: Mapped[list["Summary"]] = relationship("Summary", back_populates="email")

    # Prevent duplicate processing
    __table_args__ = (
        {"schema": None},
    )


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    email_id: Mapped[str] = mapped_column(String(36), ForeignKey("emails.id"), nullable=False)

    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    priority: Mapped[str] = mapped_column(
        Enum("high", "medium", "low", name="priority_enum"), default="medium"
    )
    completed: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="tasks")
    email: Mapped["Email"] = relationship("Email", back_populates="tasks")


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    email_id: Mapped[str] = mapped_column(String(36), ForeignKey("emails.id"), nullable=False)

    title: Mapped[str] = mapped_column(String(512), nullable=False)
    start_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    location: Mapped[Optional[str]] = mapped_column(String(512))
    organizer: Mapped[Optional[str]] = mapped_column(String(255))
    attendees: Mapped[Optional[list]] = mapped_column(JSONB)
    meeting_link: Mapped[Optional[str]] = mapped_column(String(512))
    calendar_event_id: Mapped[Optional[str]] = mapped_column(String(255))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="meetings")
    email: Mapped["Email"] = relationship("Email", back_populates="meetings")


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    email_id: Mapped[str] = mapped_column(String(36), ForeignKey("emails.id"), nullable=False)

    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(
        Enum("high", "medium", "low", name="priority_enum2"), default="medium"
    )
    key_points: Mapped[Optional[list]] = mapped_column(JSONB)
    sentiment: Mapped[Optional[str]] = mapped_column(String(32))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="summaries")
    email: Mapped["Email"] = relationship("Email", back_populates="summaries")