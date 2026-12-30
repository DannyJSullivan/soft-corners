import pytest

from stats.models import StatRole
from stats.ports import BATTING, PITCHING, RETROSHEET
from stats.rules import ZONE, count_pitch

LEFT, RIGHT, TOP, BOTTOM = ZONE


@pytest.mark.parametrize("result", ["F", "X", "D", "E", "L"])
def test_a_ball_that_was_hit_is_a_swing_with_contact(result):
    assert count_pitch(result, 100, 170) == ("ZP", "ZS", "ZC")
    assert count_pitch(result, 60, 170) == ("OP", "OS", "OC")


@pytest.mark.parametrize("result", ["S", "W", "T", "M", "O"])
def test_a_miss_is_a_swing_without_contact(result):
    assert count_pitch(result, 100, 170) == ("ZP", "ZS")
    assert count_pitch(result, 60, 170) == ("OP", "OS")


@pytest.mark.parametrize("result", ["B", "*B", "C", "H", "P", "I"])
def test_every_other_pitch_was_not_swung_at(result):
    assert count_pitch(result, 100, 170) == ("ZP",)


@pytest.mark.parametrize(
    "x, y, inside",
    [
        (LEFT, TOP, True),
        (RIGHT, BOTTOM, True),
        (LEFT - 0.01, TOP, False),
        (RIGHT + 0.01, TOP, False),
        (LEFT, TOP - 0.01, False),
        (LEFT, BOTTOM + 0.01, False),
    ],
)
def test_the_edge_belongs_to_the_zone(x, y, inside):
    assert count_pitch("C", x, y) == ("ZP" if inside else "OP",)


def test_the_names_are_not_used_for_anything_else():
    """They are added up beside the counts of box scores, and get_seasons drops the names Retrosheet has."""
    swings = {name for x in (60, 100) for name in count_pitch("X", x, 170)}
    assert len(swings) == 6
    assert swings.isdisjoint((*BATTING, *PITCHING, *RETROSHEET[StatRole.BATTING], *RETROSHEET[StatRole.PITCHING]))
