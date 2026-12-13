from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select, update

from backend.accounts import Account, Email, InviteToken, Password, StorableText
from backend.auth import (
    DatabaseSession,
    SignedInUser,
    end_session,
    hash_password,
    hash_token,
    is_password_correct,
    require_session_token,
    start_session,
)
from backend.schema import User

router = APIRouter(prefix="/auth")


class LoginRequest(BaseModel):
    email: Email
    password: StorableText


class AcceptInviteRequest(BaseModel):
    token: InviteToken
    password: Password


@router.post("/login")
def login(credentials: LoginRequest, database: DatabaseSession, response: Response) -> Account:
    user = database.scalar(
        select(User).where(User.email == credentials.email).where(User.disabled_at.is_(None))
    )
    password_hash = user.password_hash if user else None
    is_correct = is_password_correct(password_hash, credentials.password)
    if user is None or not is_correct:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "email or password is wrong")
    start_session(database, user, response)
    return Account.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    database: DatabaseSession,
    response: Response,
    token: Annotated[str, Depends(require_session_token)],
) -> None:
    end_session(database, token, response)


@router.get("/me")
def me(user: SignedInUser) -> Account:
    return Account.model_validate(user)


@router.post("/accept-invite", status_code=status.HTTP_204_NO_CONTENT)
def accept_invite(invite: AcceptInviteRequest, database: DatabaseSession) -> None:
    accepted = database.execute(
        update(User)
        .where(User.invite_token_hash == hash_token(invite.token))
        .where(User.invite_expires_at > datetime.now(UTC))
        .where(User.disabled_at.is_(None))
        .values(
            password_hash=hash_password(invite.password),
            invite_token_hash=None,
            invite_expires_at=None,
        )
    )
    database.commit()
    if accepted.rowcount != 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invite is invalid or expired")
