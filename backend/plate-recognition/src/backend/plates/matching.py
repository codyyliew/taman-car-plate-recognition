from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from backend.plates.normalise import normalise_plate

LOOK_ALIKE_GROUPS: tuple[str, ...] = ("O0DQ", "I1L", "B8", "S5", "Z2", "G6")


def _build_canonical_characters(groups: Iterable[str]) -> dict[str, str]:
    return {member: group[0] for group in groups for member in group}


CANONICAL_CHARACTERS = _build_canonical_characters(LOOK_ALIKE_GROUPS)


class MatchRule(StrEnum):
    EXACT = "exact"
    LOOK_ALIKE = "look_alike"
    AMBIGUOUS = "ambiguous"
    NO_MATCH = "no_match"


@dataclass(frozen=True)
class PlateMatch:
    read_plate: str
    rule: MatchRule
    candidates: tuple[str, ...]

    @property
    def is_matched(self) -> bool:
        return self.rule in (MatchRule.EXACT, MatchRule.LOOK_ALIKE)

    @property
    def registered_plate(self) -> str:
        if not self.is_matched:
            raise LookupError(f"read {self.read_plate!r} matched no single plate: {self.rule}")
        return self.candidates[0]


def look_alike_key(normalised_plate: str) -> str:
    return "".join(CANONICAL_CHARACTERS.get(char, char) for char in normalised_plate)


class PlateMatcher:
    def __init__(self, registered_plates: Iterable[str]) -> None:
        self._exact: frozenset[str] = frozenset(
            normalise_plate(plate) for plate in registered_plates
        )
        by_key: defaultdict[str, set[str]] = defaultdict(set)
        for plate in self._exact:
            by_key[look_alike_key(plate)].add(plate)
        self._by_look_alike_key = {key: tuple(sorted(plates)) for key, plates in by_key.items()}

    def match(self, raw_read: str) -> PlateMatch:
        read_plate = normalise_plate(raw_read)
        if read_plate in self._exact:
            return PlateMatch(read_plate, MatchRule.EXACT, (read_plate,))
        candidates = self._by_look_alike_key.get(look_alike_key(read_plate), ())
        return PlateMatch(read_plate, _rule_for_look_alike_candidates(candidates), candidates)


def _rule_for_look_alike_candidates(candidates: tuple[str, ...]) -> MatchRule:
    if not candidates:
        return MatchRule.NO_MATCH
    if len(candidates) == 1:
        return MatchRule.LOOK_ALIKE
    return MatchRule.AMBIGUOUS
