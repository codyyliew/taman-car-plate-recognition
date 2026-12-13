from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

UserRole = Literal["committee", "guard"]


def require_storable(text: str) -> str:
    if "\x00" in text:
        raise ValueError("text must not contain NUL characters")
    text.encode()
    return text


StorableText = Annotated[str, AfterValidator(require_storable)]
Password = Annotated[StorableText, Field(min_length=12, max_length=256)]
InviteToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


def lowercase(email: str) -> str:
    return email.lower()


Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$"),
    AfterValidator(require_storable),
    AfterValidator(lowercase),
]


class Account(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    role: UserRole
