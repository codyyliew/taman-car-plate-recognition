from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass


class NoReadsToVoteError(ValueError):
    pass


class InvalidConfidenceError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class TextSighting:
    text: str
    confidence: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise InvalidConfidenceError(
                f"confidence must be within 0 and 1, got {self.confidence}"
            )


@dataclass(frozen=True, slots=True)
class VotedPlate:
    text: str
    confidence: float


def heaviest_key[Key: str | int](weights: dict[Key, float]) -> Key:
    return max(weights, key=lambda key: (weights[key], key))


def vote_length(sightings: Sequence[TextSighting]) -> int:
    weight_by_length: defaultdict[int, float] = defaultdict(float)
    for sighting in sightings:
        weight_by_length[len(sighting.text)] += sighting.confidence
    return heaviest_key(weight_by_length)


def vote_character(
    sightings: Sequence[TextSighting], position: int, sighting_count: int
) -> tuple[str, float]:
    weight_by_character: defaultdict[str, float] = defaultdict(float)
    for sighting in sightings:
        weight_by_character[sighting.text[position]] += sighting.confidence
    winner = heaviest_key(weight_by_character)
    return winner, weight_by_character[winner] / sighting_count


def vote_plate(sightings: Sequence[TextSighting], min_votes: int = 1) -> VotedPlate:
    if not sightings:
        raise NoReadsToVoteError("cannot vote on a plate with no reads")
    length = vote_length(sightings)
    same_length = [sighting for sighting in sightings if len(sighting.text) == length]
    vote_count = max(len(sightings), min_votes)
    votes = [vote_character(same_length, position, vote_count) for position in range(length)]
    return VotedPlate(
        text="".join(character for character, _ in votes),
        confidence=min(share for _, share in votes),
    )
