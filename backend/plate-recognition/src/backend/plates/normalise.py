import string
import unicodedata

PLATE_CHARACTERS = frozenset(string.ascii_uppercase + string.digits)


class InvalidPlateError(ValueError):
    pass


def normalise_plate(raw_plate: str) -> str:
    compatible = unicodedata.normalize("NFKC", raw_plate).upper()
    normalised = "".join(char for char in compatible if char in PLATE_CHARACTERS)
    if not normalised:
        raise InvalidPlateError(f"plate {raw_plate!r} has no letters or digits")
    return normalised
