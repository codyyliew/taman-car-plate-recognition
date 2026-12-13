from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.accounts import Account, Email, UserRole
from backend.auth import DatabaseSession, hash_token, new_token, require_committee
from backend.config import get_settings
from backend.schema import User

INVITE_LIFETIME = timedelta(hours=72)

router = APIRouter(prefix="/users", dependencies=[Depends(require_committee)])


class InviteRequest(BaseModel):
    email: Email
    display_name: str = Field(min_length=1, max_length=200)
    role: UserRole


class Invite(BaseModel):
    user: Account
    invite_url: str
    invite_expires_at: datetime


def invite_url_for(token: str) -> str:
    return f"{get_settings().admin_web_origin}/accept-invite#token={token}"


@router.post("", status_code=status.HTTP_201_CREATED)
def invite_user(invite: InviteRequest, database: DatabaseSession) -> Invite:
    if database.scalar(select(User.id).where(User.email == invite.email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "a user with this email already exists")
    token = new_token()
    user = User(
        email=invite.email,
        display_name=invite.display_name,
        role=invite.role,
        invite_token_hash=hash_token(token),
        invite_expires_at=datetime.now(UTC) + INVITE_LIFETIME,
    )
    database.add(user)
    database.commit()
    return Invite(
        user=Account.model_validate(user),
        invite_url=invite_url_for(token),
        invite_expires_at=user.invite_expires_at,
    )
