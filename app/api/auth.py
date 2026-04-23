"""
Google OAuth2 authentication endpoints.
"""
from datetime import datetime, timedelta, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from jose import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import AuthResponse, GoogleAuthRequest
from app.config import get_settings
from app.db.database import get_db
from app.db.models import User
from app.services.gmail_service import (
    exchange_code_for_tokens,
    get_authorization_url,
    get_user_info,
)

router = APIRouter(prefix="/auth", tags=["auth"])
log = structlog.get_logger(__name__)
settings = get_settings()


def create_access_token(user_id: str) -> str:
    """Create a JWT access token for the given user_id."""
    payload = {
        "sub": user_id,
        "exp": datetime.now(tz=timezone.utc) + timedelta(days=7),
        "iat": datetime.now(tz=timezone.utc),
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm="HS256")


@router.get("/google", summary="Start Google OAuth flow")
async def google_auth_start():
    """Redirect user to Google's OAuth consent screen."""
    auth_url, state = get_authorization_url()
    return RedirectResponse(url=auth_url)


@router.get("/google/callback", response_model=AuthResponse, summary="Google OAuth callback")
async def google_auth_callback(
    code: str,
    state: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Handle the OAuth callback.
    Exchange code → tokens, upsert User, return JWT.
    """
    try:
        tokens = exchange_code_for_tokens(code)
        user_info = get_user_info(tokens["access_token"])
    except Exception as e:
        log.error("oauth_callback_error", error=str(e))
        raise HTTPException(status_code=400, detail=f"OAuth error: {e}")

    google_id = user_info.get("id") or user_info.get("sub")
    email = user_info.get("email")

    if not google_id or not email:
        raise HTTPException(status_code=400, detail="Could not retrieve user profile.")

    # Upsert user
    result = await db.execute(select(User).where(User.google_id == google_id))
    user = result.scalar_one_or_none()

    if user:
        user.access_token = tokens["access_token"]
        if tokens.get("refresh_token"):
            user.refresh_token = tokens["refresh_token"]
        user.token_expiry = tokens.get("token_expiry")
        user.name = user_info.get("name")
        user.picture = user_info.get("picture")
    else:
        user = User(
            google_id=google_id,
            email=email,
            name=user_info.get("name"),
            picture=user_info.get("picture"),
            access_token=tokens["access_token"],
            refresh_token=tokens.get("refresh_token"),
            token_expiry=tokens.get("token_expiry"),
        )
        db.add(user)

    await db.commit()
    await db.refresh(user)

    log.info("user_authenticated", user_id=user.id, email=user.email)

    return AuthResponse(
        access_token=create_access_token(user.id),
        user_id=user.id,
        email=user.email,
        name=user.name,
    )


@router.post("/google", response_model=AuthResponse, summary="Exchange code for token (JSON)")
async def google_auth_json(
    body: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Same as callback but accepts JSON body (for SPA / mobile clients)."""
    return await google_auth_callback(code=body.code, state=body.state, db=db)