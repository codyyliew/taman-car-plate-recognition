import pytest

from backend.plates.voting import (
    InvalidConfidenceError,
    NoReadsToVoteError,
    TextSighting,
    VotedPlate,
    vote_plate,
)


def sightings(*reads: tuple[str, float]) -> list[TextSighting]:
    return [TextSighting(text=text, confidence=confidence) for text, confidence in reads]


def test_each_character_takes_the_confidence_weighted_majority():
    voted = vote_plate(
        sightings(("WXY1Z34", 0.8), ("WXY1234", 0.9), ("VVXY1234", 0.3), ("WXY1234", 0.85))
    )

    assert voted.text == "WXY1234"


def test_agreeing_reads_keep_their_average_confidence():
    voted = vote_plate(sightings(("WXY1234", 0.9), ("WXY1234", 0.96)))

    assert voted == VotedPlate(text="WXY1234", confidence=pytest.approx(0.93))


def test_disagreement_lowers_the_voted_confidence():
    agreeing = vote_plate(sightings(("WXY1234", 0.9), ("WXY1234", 0.9), ("WXY1234", 0.9)))
    disputed = vote_plate(sightings(("WXY1234", 0.9), ("WXY1234", 0.9), ("WXY1Z34", 0.9)))

    assert disputed.text == "WXY1234"
    assert disputed.confidence == pytest.approx(0.6)
    assert disputed.confidence < agreeing.confidence


def test_reads_of_another_length_count_against_the_confidence():
    voted = vote_plate(sightings(("JQB1", 0.9), ("JQB1", 0.9), ("JQB11", 0.9), ("JQB1", 0.9)))

    assert voted == VotedPlate(text="JQB1", confidence=pytest.approx(0.675))


def test_a_single_read_is_its_own_vote():
    assert vote_plate(sightings(("V1234A", 0.7))) == VotedPlate("V1234A", pytest.approx(0.7))


def test_voting_on_no_reads_is_refused():
    with pytest.raises(NoReadsToVoteError):
        vote_plate([])


def test_fewer_reads_than_the_minimum_count_the_missing_votes_as_zero():
    voted = vote_plate(sightings(("WXY1234", 0.9)), min_votes=3)

    assert voted == VotedPlate(text="WXY1234", confidence=pytest.approx(0.3))


@pytest.mark.parametrize("bad_confidence", [-0.1, 1.5, float("nan")])
def test_a_confidence_outside_zero_to_one_is_refused(bad_confidence):
    with pytest.raises(InvalidConfidenceError):
        TextSighting(text="WXY1234", confidence=bad_confidence)
