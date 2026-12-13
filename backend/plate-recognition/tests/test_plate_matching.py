import pytest

from backend.plates.matching import MatchRule, PlateMatcher, look_alike_key
from backend.plates.normalise import InvalidPlateError

MALAYSIAN_PLATES = [
    "WXY 1234",
    "JQB 1",
    "V 1234 A",
    "SAA 1234 A",
    "QAA 1234",
    "KV 1234",
    "ZB 1234",
    "WAJA 1",
    "PUTRAJAYA 1",
    "J 1 A",
]


@pytest.mark.parametrize("registered_plate", MALAYSIAN_PLATES)
def test_each_plate_format_matches_exactly_despite_spacing_and_case(registered_plate):
    matcher = PlateMatcher(MALAYSIAN_PLATES)
    read = registered_plate.lower().replace(" ", "")
    result = matcher.match(read)
    assert result.rule is MatchRule.EXACT
    assert result.is_matched
    assert result.registered_plate == registered_plate.replace(" ", "")


@pytest.mark.parametrize(
    ("registered_plate", "misread"),
    [
        ("WXY 1234", "WXY 1Z34"),
        ("J 1 A", "J I A"),
        ("WAJA 1", "WAJA L"),
        ("V 1234 A", "V 1Z34 A"),
        ("SAA 1234 A", "5AA 1234 A"),
        ("QAA 1234", "0AA 1234"),
        ("PUTRAJAYA 1", "PUTRAJAYA I"),
    ],
)
def test_each_plate_format_matches_a_look_alike_misread(registered_plate, misread):
    result = PlateMatcher(MALAYSIAN_PLATES).match(misread)
    assert result.rule is MatchRule.LOOK_ALIKE
    assert result.registered_plate == registered_plate.replace(" ", "")


@pytest.mark.parametrize(
    ("group", "registered_plate"),
    [
        ("O0DQ", "WO 7"),
        ("I1L", "WI 7"),
        ("B8", "WB 7"),
        ("S5", "WS 7"),
        ("Z2", "WZ 7"),
        ("G6", "WG 7"),
    ],
)
def test_every_member_of_each_look_alike_group_matches(group, registered_plate):
    matcher = PlateMatcher([registered_plate])
    for member in group:
        read = f"W{member}7"
        result = matcher.match(read)
        expected_rule = MatchRule.EXACT if read == "W" + group[0] + "7" else MatchRule.LOOK_ALIKE
        assert result.rule is expected_rule, read
        assert result.registered_plate == registered_plate.replace(" ", "")


@pytest.mark.parametrize(
    ("first", "second"),
    [("WO 7", "WI 7"), ("WB 7", "WS 7"), ("WZ 7", "WG 7"), ("WO 7", "W7")],
)
def test_characters_from_different_groups_do_not_match(first, second):
    result = PlateMatcher([first]).match(second)
    assert result.rule is MatchRule.NO_MATCH
    assert not result.is_matched


def test_look_alike_read_close_to_two_registered_plates_is_ambiguous_not_matched():
    matcher = PlateMatcher(["WXY 1234", "WXY 1Z34"])
    ambiguous = matcher.match("WXY IZ34")
    assert ambiguous.rule is MatchRule.AMBIGUOUS
    assert not ambiguous.is_matched
    assert ambiguous.candidates == ("WXY1234", "WXY1Z34")
    with pytest.raises(LookupError):
        _ = ambiguous.registered_plate


def test_ambiguous_is_distinct_from_no_match():
    matcher = PlateMatcher(["B 1", "8 1"])
    assert matcher.match("B I").rule is MatchRule.AMBIGUOUS
    assert matcher.match("C 1").rule is MatchRule.NO_MATCH


def test_no_match_has_no_registered_plate():
    result = PlateMatcher(MALAYSIAN_PLATES).match("ABC 999")
    assert result.rule is MatchRule.NO_MATCH
    assert result.candidates == ()
    with pytest.raises(LookupError):
        _ = result.registered_plate


def test_exact_match_wins_over_a_look_alike_twin():
    matcher = PlateMatcher(["WO 1", "W0 1"])
    result = matcher.match("w0-1")
    assert result.rule is MatchRule.EXACT
    assert result.registered_plate == "W01"


def test_registered_plates_differing_only_in_spacing_are_one_plate():
    result = PlateMatcher(["WXY 1234", "wxy1234"]).match("WXY I234")
    assert result.rule is MatchRule.LOOK_ALIKE
    assert result.registered_plate == "WXY1234"


def test_short_plate_does_not_match_a_longer_plate_sharing_its_prefix():
    matcher = PlateMatcher(["J 1 A", "WAJA 1"])
    assert matcher.match("J 1").rule is MatchRule.NO_MATCH
    assert matcher.match("WAJA 11").rule is MatchRule.NO_MATCH


def test_matcher_refuses_a_read_with_no_letters_or_digits():
    with pytest.raises(InvalidPlateError):
        PlateMatcher(MALAYSIAN_PLATES).match(" - ")


def test_empty_registered_list_matches_nothing():
    assert PlateMatcher([]).match("WXY 1234").rule is MatchRule.NO_MATCH


def test_look_alike_key_maps_each_group_to_one_character():
    assert look_alike_key("O0DQI1LB8S5Z2G6A") == "OOOOIIIBBSSZZGGA"
