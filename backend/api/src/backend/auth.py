import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Cookie, Depends, HTTPException, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.audit import act_as
from backend.config import get_settings
from backend.db import open_session
from backend.schema import User, UserSession

SESSION_COOKIE = "session"
SESSION_LIFETIME = timedelta(days=7)
PASSWORD_HASHER = PasswordHasher()
UNKNOWN_USER_PASSWORD_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    return PASSWORD_HASHER.hash(password)


def is_password_correct(password_hash: str | None, password: str) -> bool:
    try:
        PASSWORD_HASHER.verify(password_hash or UNKNOWN_USER_PASSWORD_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return password_hash is not None


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def is_secure_origin() -> bool:
    return get_settings().admin_web_origin.startswith("https://")


def start_session(database: Session, user: User, response: Response) -> None:
    token = new_token()
    database.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        )
    )
    database.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=is_secure_origin(),
        samesite="lax",
    )


def end_session(database: Session, token: str, response: Response) -> None:
    database.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
    database.commit()
    response.delete_cookie(SESSION_COOKIE, httponly=True, secure=is_secure_origin(), samesite="lax")


def not_authenticated() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")


def find_signed_in_user(database: Session, token: str) -> User:
    signed_in = database.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(UserSession.token_hash == hash_token(token))
        .where(UserSession.expires_at > datetime.now(UTC))
        .where(User.disabled_at.is_(None))
    )
    if signed_in is None:
        raise not_authenticated()
    return signed_in


DatabaseSession = Annotated[Session, Depends(open_session)]
SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


def require_session_token(session: SessionToken = None) -> str:
    if not session:
        raise not_authenticated()
    return session


def require_user(
    database: DatabaseSession, token: Annotated[str, Depends(require_session_token)]
) -> User:
    signed_in = find_signed_in_user(database, token)
    act_as(database, signed_in.id)
    return signed_in


SignedInUser = Annotated[User, Depends(require_user)]


def require_committee(user: SignedInUser) -> User:
    if user.role != "committee":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "committee only")
    return user
