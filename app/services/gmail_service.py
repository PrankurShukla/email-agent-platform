"""
Gmail Service — wraps Google's Gmail API.
Handles OAuth token refresh, email fetching, and content parsing.
"""
import base64
import email as email_lib
from datetime import datetime, timezone
from typing import Any, Optional

import structlog
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]


def build_oauth_flow() -> Flow:
    """Create a Google OAuth2 flow instance."""
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uris": [settings.google_redirect_uri],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }
    flow = Flow.from_client_config(client_config, scopes=SCOPES)
    flow.redirect_uri = settings.google_redirect_uri
    return flow


def get_authorization_url() -> tuple[str, str]:
    """Return (authorization_url, state) for the OAuth redirect."""
    flow = build_oauth_flow()
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return auth_url, state


def exchange_code_for_tokens(code: str) -> dict[str, Any]:
    """Exchange an auth code for access + refresh tokens."""
    flow = build_oauth_flow()
    flow.fetch_token(code=code)
    creds = flow.credentials
    return {
        "access_token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_expiry": creds.expiry,
    }


def get_user_info(access_token: str) -> dict[str, Any]:
    """Fetch the authenticated user's profile."""
    creds = Credentials(token=access_token)
    service = build("oauth2", "v2", credentials=creds)
    return service.userinfo().get().execute()


def _build_gmail_service(access_token: str, refresh_token: str) -> Any:
    """Build an authenticated Gmail service client."""
    creds = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=SCOPES,
    )
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("gmail", "v1", credentials=creds)


def _decode_body(payload: dict) -> str:
    """Recursively decode the email body from Gmail API payload."""
    body = ""
    if payload.get("body", {}).get("data"):
        raw = payload["body"]["data"]
        body = base64.urlsafe_b64decode(raw + "==").decode("utf-8", errors="replace")
    elif payload.get("parts"):
        for part in payload["parts"]:
            if part.get("mimeType") in ("text/plain", "text/html"):
                raw = part.get("body", {}).get("data", "")
                if raw:
                    body += base64.urlsafe_b64decode(raw + "==").decode("utf-8", errors="replace")
            elif part.get("parts"):
                body += _decode_body(part)
    return body


def _extract_header(headers: list[dict], name: str) -> Optional[str]:
    """Return the value of a named header."""
    for h in headers:
        if h["name"].lower() == name.lower():
            return h["value"]
    return None


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
def fetch_recent_emails(
    access_token: str,
    refresh_token: str,
    max_results: int = 20,
    after_timestamp: Optional[int] = None,
) -> list[dict[str, Any]]:
    """
    Fetch recent unread emails from Gmail.

    Returns a list of parsed email dicts:
    {
        gmail_message_id, thread_id, sender, subject,
        body, received_at
    }
    """
    service = _build_gmail_service(access_token, refresh_token)
    query = "is:unread"
    if after_timestamp:
        query += f" after:{after_timestamp}"

    results = (
        service.users()
        .messages()
        .list(userId="me", q=query, maxResults=max_results)
        .execute()
    )

    messages = results.get("messages", [])
    log.info("gmail_fetch", count=len(messages))

    parsed = []
    for msg_ref in messages:
        try:
            msg = service.users().messages().get(
                userId="me", id=msg_ref["id"], format="full"
            ).execute()

            payload = msg.get("payload", {})
            headers = payload.get("headers", [])

            received_ts = int(msg.get("internalDate", 0)) // 1000
            received_at = datetime.fromtimestamp(received_ts, tz=timezone.utc) if received_ts else None

            parsed.append({
                "gmail_message_id": msg["id"],
                "thread_id": msg.get("threadId"),
                "sender": _extract_header(headers, "From") or "Unknown",
                "subject": _extract_header(headers, "Subject") or "(No Subject)",
                "body": _decode_body(payload),
                "received_at": received_at,
            })
        except HttpError as e:
            log.warning("gmail_message_fetch_error", msg_id=msg_ref["id"], error=str(e))

    return parsed


def mark_email_read(access_token: str, refresh_token: str, message_id: str) -> None:
    """Remove the UNREAD label from a Gmail message."""
    service = _build_gmail_service(access_token, refresh_token)
    service.users().messages().modify(
        userId="me",
        id=message_id,
        body={"removeLabelIds": ["UNREAD"]},
    ).execute()