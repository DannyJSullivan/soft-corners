import pytest

from stats.models import StatRole
from stats.ports import BATTING, PITCHING, RETROSHEET
from stats.rules import (
    ADVANCED,
    MAIN,
    SWINGS,
    TYPICAL_SWINGS,
    ZONE,
    Counts,
    Milestone,
    add_up,
    charted,
    count_pitch,
    next_milestone,
    season_counts,
)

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


# --- what a player page shows ----------------------------------------------------------


def write(stats, counts, partial=()):
    made = Counts(counts, frozenset(partial))
    return {stat.name: stat.write(made).text for stat in stats}


HITTER = {"G": 99, "AB": 352, "H": 90, "2B": 15, "3B": 1, "HR": 21, "RBI": 69, "BB": 79, "SO": 141, "SB": 7, "HBP": 3}
PITCHER = {
    "G": 32, "GS": 32, "W": 10, "L": 11, "OUTS": 523, "H": 146, "ER": 74, "BB": 49, "SO": 200, "HR": 20, "BF": 712
}  # fmt: skip


def test_a_hitter():
    assert write(MAIN["batting"], HITTER) == {
        "G": "99", "PA": "434", "AVG": ".256", "OBP": ".396", "SLG": ".483", "OPS": ".879",
        "HR": "21", "RBI": "69", "SB": "7", "BB%": "18.2%", "K%": "32.5%",
    }  # fmt: skip
    assert write(ADVANCED["batting"], HITTER) == {
        "ISO": ".227", "BABIP": ".363", "BB/K": "0.56", "HR rate": "4.8%", "XBH rate": "8.5%"
    }  # fmt: skip


def test_a_pitcher():
    assert write(MAIN["pitching"], PITCHER) == {
        "G": "32", "GS": "32", "W": "10", "L": "11", "SV": "0",
        "IP": "174.1", "ERA": "3.82", "WHIP": "1.12", "SO": "200", "BB": "49",
    }  # fmt: skip
    assert write(ADVANCED["pitching"], PITCHER) == {
        "K%": "28.1%", "BB%": "6.9%", "K-BB%": "21.2%", "K/BB": "4.08", "HR/9": "1.03"
    }  # fmt: skip


@pytest.mark.parametrize(
    "strikeouts, walks, written", [(1, 3, "-20.0%"), (0, 1, "-10.0%"), (2, 2, "0.0%"), (3, 0, "30.0%")]
)
def test_more_walks_than_strikeouts_is_below_zero(strikeouts, walks, written):
    assert write(ADVANCED["pitching"], {"SO": strikeouts, "BB": walks, "BF": 10})["K-BB%"] == written


def test_a_number_that_rounds_to_zero_has_no_minus_sign():
    assert write(ADVANCED["pitching"], {"SO": 0, "BB": 1, "BF": 3000})["K-BB%"] == "0.0%"


def test_swings():
    counts = {"ZP": 200, "ZS": 130, "ZC": 110, "OP": 200, "OS": 60, "OC": 37}
    assert write(SWINGS, counts) == {
        "O-Swing": "30.0%", "Z-Swing": "65.0%", "Swing": "47.5%",
        "O-Contact": "61.7%", "Z-Contact": "84.6%", "Contact": "77.4%", "SwStr": "10.8%",
    }  # fmt: skip


@pytest.mark.parametrize(
    "hits, at_bats, average",
    [(1, 16, ".063"), (1, 1, "1.000"), (0, 3, ".000"), (2, 3, ".667"), (1, 2000, ".001"), (0, 0, None)],
)
def test_a_half_goes_up_and_nothing_divides_by_zero(hits, at_bats, average):
    assert write(MAIN["batting"], {"H": hits, "AB": at_bats})["AVG"] == average


def test_ops_adds_what_is_written_for_the_two():
    # As MLB.com does. Before rounding they are .3724 and .5922, which add up to .965.
    ohtani_2021 = {"AB": 537, "H": 138, "2B": 26, "3B": 8, "HR": 46, "BB": 96, "HBP": 4, "SF": 2}
    written = write(MAIN["batting"], ohtani_2021)
    assert (written["OBP"], written["SLG"], written["OPS"]) == (".372", ".592", ".964")


def test_a_count_with_a_gap_is_a_minimum_and_a_rate_that_needs_it_is_left_out():
    written = write(MAIN["batting"], HITTER, {"BB", "SB"})
    assert (written["PA"], written["SB"], written["RBI"]) == ("434+", "7+", "69")
    assert (written["AVG"], written["SLG"]) == (".256", ".483")
    assert [written[name] for name in ("OBP", "OPS", "BB%", "K%")] == [None] * 4

    written = write(MAIN["pitching"], {"OUTS": 523}, {"ER", "SO", "OUTS"})
    assert (written["IP"], written["SO"], written["ERA"]) == ("174.1+", None, None)


def test_a_gap_is_told_from_a_rate_that_nobody_can_work_out():
    counts = Counts({"BB": 3}, frozenset({"BB"}))
    gaps = {stat.name for stat in MAIN["batting"] if stat.write(counts).gap}
    assert gaps == {"PA", "OBP", "OPS", "BB%", "K%"}
    assert MAIN["batting"][2].write(counts).text is None  # an average without an at-bat


def test_rates_come_from_the_sums():
    total = add_up([Counts({"H": 1, "AB": 1}), Counts({"H": 1, "AB": 9}, frozenset({"SO"}))])
    assert write(MAIN["batting"], total.counts)["AVG"] == ".200"
    assert total.partial == {"SO"}


def test_a_sacrifice_fly_before_1954_counts_as_a_bunt():
    ruth_1927 = {"AB": 540, "H": 192, "BB": 137, "SF": 11, "SH": 3}
    before = season_counts(1953, 151, ruth_1927, frozenset({"SF", "SO"}))
    after = season_counts(1954, 151, ruth_1927, frozenset({"SF", "SO"}))

    written = write(MAIN["batting"], before.counts, before.partial)
    assert (written["G"], written["PA"], written["OBP"]) == ("151", "691", ".486")
    assert write(MAIN["batting"], after.counts)["OBP"] == ".478"
    assert (before.partial, after.partial) == ({"SO"}, {"SO", "SF"})


def test_every_stat_uses_counts_that_exist():
    """A wrong name would silently be zero."""

    class Names(dict):
        used = set()

        def get(self, name, default=None):
            self.used.add(name)
            return 7

    known = {"batting": {*BATTING, "G"}, "pitching": {*PITCHING, "G"}}
    for role, names in known.items():
        Names.used = set()
        for stat in (*MAIN[role], *ADVANCED[role]):
            stat.write(Counts(Names()))
        assert names >= Names.used
    Names.used = set()
    for stat in SWINGS:
        stat.write(Counts(Names()))
    assert {name for x in (60, 100) for name in count_pitch("X", x, 170)} == Names.used == set(TYPICAL_SWINGS)
    for role, names in known.items():
        Names.used = set()
        next_milestone(role, Counts(Names()))
        assert Names.used and names >= Names.used


# --- milestones ------------------------------------------------------------------------


def test_the_closest_milestone_for_its_size():
    # 43 of 100 home runs are left, and 200 of 500 hits.
    assert next_milestone("batting", Counts({"HR": 57, "H": 300})) == Milestone("hits", "300", "500", "200")
    assert next_milestone("batting", Counts({"HR": 57, "H": 280})) == Milestone("home runs", "57", "100", "43")
    assert next_milestone("pitching", Counts({"SO": 2950, "W": 201})) == Milestone(
        "strikeouts", "2,950", "3,000", "50"
    )


def test_a_milestone_that_was_reached_gives_way_to_the_next():
    assert next_milestone("batting", Counts({"HR": 100})) == Milestone("home runs", "100", "200", "100")


@pytest.mark.parametrize("counts, partial", [({}, ()), ({"HR": 0, "H": 0}, ()), ({"HR": 99}, ("HR",))])
def test_a_count_of_zero_or_with_a_gap_has_no_milestone(counts, partial):
    assert next_milestone("batting", Counts(counts, frozenset(partial))) is None


def test_the_charts():
    assert [charted(role).name for role in StatRole] == ["OPS", "ERA"]
