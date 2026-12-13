from typing import Annotated

from pydantic import AfterValidator, Field, StringConstraints

from backend.accounts import require_storable
from backend.plates import normalise_plate

PLATE_MAX_LENGTH = 20
LARGEST_DATABASE_ID = 2**63 - 1

DatabaseId = Annotated[int, Field(ge=1, le=LARGEST_DATABASE_ID)]


def require_storable_plate(plate: str) -> str:
    if len(normalise_plate(plate)) > PLATE_MAX_LENGTH:
        raise ValueError(f"plate must have at most {PLATE_MAX_LENGTH} letters and digits")
    return plate


def trimmed_text(max_length: int, min_length: int = 0) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)


Unit = Annotated[str, trimmed_text(100, min_length=1), AfterValidator(require_storable)]
ContactName = Annotated[str, trimmed_text(200), AfterValidator(require_storable)]
ContactPhone = Annotated[str, trimmed_text(50), AfterValidator(require_storable)]
Plate = Annotated[
    str,
    trimmed_text(PLATE_MAX_LENGTH, min_length=1),
    AfterValidator(require_storable),
    AfterValidator(require_storable_plate),
]
