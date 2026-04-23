"""
Shared state object for the LangGraph email processing workflow.
All agents read from and write to this TypedDict.
"""
from typing import Optional, TypedDict, Any


class TaskItem(TypedDict):
    title: str
    description: Optional[str]
    deadline: Optional[str]      # ISO-8601 string
    priority: str                # high | medium | low


class MeetingItem(TypedDict):
    title: str
    start_time: Optional[str]   # ISO-8601 string
    end_time: Optional[str]
    location: Optional[str]
    organizer: Optional[str]
    attendees: list[str]
    meeting_link: Optional[str]


class EmailAgentState(TypedDict):
    """
    Shared state passed between all nodes in the LangGraph graph.
    """
    # Input fields
    user_id: str
    email_id: str           # internal DB id (UUID)
    gmail_message_id: str
    sender: str
    subject: str
    email_content: str

    # Routing decision
    route: Optional[str]    # "task" | "meeting" | "summary" | "all"

    # Agent outputs
    tasks: list[TaskItem]
    meeting: Optional[MeetingItem]
    summary: Optional[str]
    key_points: Optional[list[str]]
    priority: Optional[str]     # high | medium | low
    sentiment: Optional[str]    # positive | neutral | negative

    # Validation / error tracking
    validation_errors: list[str]
    processing_errors: list[str]

    # Metadata
    agent_logs: list[dict[str, Any]]