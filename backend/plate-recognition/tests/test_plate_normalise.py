import pytest

from backend.plates.normalise import InvalidPlateError, normalise_plate


@pytest.mark.parametrize(
    ("raw_plate", "expected"),
    [
        ("WXY 1234", "WXY1234"),
        ("wxy1234", "WXY1234"),
        ("  W-X.Y 12/34 ", "WXY1234"),
        ("V 1234 A", "V1234A"),
        ("JQB 1", "JQB1"),
        ("SAA 1234 A", "SAA1234A"),
        ("QAA 1234", "QAA1234"),
        ("ZB 1234", "ZB1234"),
        ("WAJA 1", "WAJA1"),
        ("PUTRAJAYA 1", "PUTRAJAYA1"),
        ("J 1 A", "J1A"),
        ("\uff37\uff38\uff39\u3000\uff11\uff12\uff13\uff14", "WXY1234"),
        ("wxy\t1234\n", "WXY1234"),
    ],
)
def test_normalise_plate_uppercases_and_strips_separators(raw_plate, expected):
    assert normalise_plate(raw_plate) == expected


@pytest.mark.parametrize("raw_plate", ["", "   ", "-./", "é ü", "١٢٣"])
def test_normalise_plate_refuses_a_plate_with_no_letters_or_digits(raw_plate):
    with pytest.raises(InvalidPlateError):
        normalise_plate(raw_plate)


def test_normalise_plate_is_idempotent():
    once = normalise_plate("wxy 1234")
    assert normalise_plate(once) == once


@pytest.mark.parametrize("raw_plate", ["WXYé1234", "WXY 1234 中", "ß1", "WXY1234́"])
def test_normalise_plate_refuses_a_character_that_is_not_a_plate_character_or_separator(
    raw_plate,
):
    with pytest.raises(InvalidPlateError):
        normalise_plate(raw_plate)
