import string
import unicodedata

PLATE_CHARACTERS = frozenset(string.ascii_letters + string.digits)
SEPARATOR_CATEGORY_PREFIXES = ("Z", "P")


class InvalidPlateError(ValueError):
    pass


def is_separator(char: str) -> bool:
    return char.isspace() or unicodedata.category(char).startswith(SEPARATOR_CATEGORY_PREFIXES)


def keep_plate_character(char: str, raw_plate: str) -> str:
    if char in PLATE_CHARACTERS:
        return char.upper()
    if is_separator(char):
        return ""
    raise InvalidPlateError(f"plate {raw_plate!r} has a character that is not a letter or digit")


def normalise_plate(raw_plate: str) -> str:
    compatible = unicodedata.normalize("NFKC", raw_plate)
    normalised = "".join(keep_plate_character(char, raw_plate) for char in compatible)
    if not normalised:
        raise InvalidPlateError(f"plate {raw_plate!r} has no letters or digits")
    return normalised
