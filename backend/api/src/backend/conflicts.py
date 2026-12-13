from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError


def violated_constraint(error: IntegrityError) -> str:
    diagnostics = getattr(error.orig, "diag", None)
    return getattr(diagnostics, "constraint_name", None) or ""


def conflict_for(error: IntegrityError, messages: dict[str, str]) -> HTTPException:
    message = messages.get(violated_constraint(error))
    if message is None:
        raise error
    return HTTPException(status.HTTP_409_CONFLICT, message)
