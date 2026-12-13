import unicodedata
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints

from backend.accounts import require_storable
from backend.plates import normalise_plate

PLATE_MAX_LENGTH = 20
LARGEST_DATABASE_ID = 2**63 - 1

DatabaseId = Annotated[int, Field(ge=1, le=LARGEST_DATABASE_ID)]


def require_storable_plate(plate: str) -> str:
    if len(normalise_plate(plate)) > PLATE_MAX_LENGTH:
        raise ValueError(f"plate must have at most {PLATE_MAX_LENGTH} letters and digits")
    return plate


def require_single_line(text: str) -> str:
    if any(unicodedata.category(char) == "Cc" for char in text):
        raise ValueError("text must be one line without control characters")
    return text


def blank_as_missing(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    return value


def trimmed_text(max_length: int, min_length: int = 0) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)


STORABLE_LINE = (AfterValidator(require_storable), AfterValidator(require_single_line))

Unit = Annotated[str, trimmed_text(100, min_length=1), *STORABLE_LINE]
ContactNameText = Annotated[str, trimmed_text(200), *STORABLE_LINE]
ContactPhoneText = Annotated[str, trimmed_text(50), *STORABLE_LINE]
ContactName = Annotated[ContactNameText | None, BeforeValidator(blank_as_missing)]
ContactPhone = Annotated[ContactPhoneText | None, BeforeValidator(blank_as_missing)]
Plate = Annotated[
    str,
    trimmed_text(PLATE_MAX_LENGTH, min_length=1),
    *STORABLE_LINE,
    AfterValidator(require_storable_plate),
]
