import json
from datetime import date
from decimal import Decimal

import pytest

from integrations.natstat import games
from integrations.natstat.client import NatStatError

DAY = date(2026, 6, 14)


def performance(player_id="11", team_id="7", kind="B", starter="Y", **counts):
    names = games.BATTING if kind == "B" else [name for name in games.PITCHING if name not in ("GS", "OUTS")]
    stats = dict.fromkeys(names, "0") | ({"IP": "0.0"} if kind == "P" else {}) | counts
    return {
        "player_id": player_id, "player": f"Player {player_id}", "player_type": kind, "team_id": team_id,
        "starter": starter, "perf_score": "1", "stats": stats,
    }  # fmt: skip


def game(game_id="100", *lines, status="Final", league="", home="7", day="2026-06-14"):
    return {
        "id": game_id, "status": status, "league": league, "game_day": day,
        "visitor": {"id": "8"}, "home": {"id": home}, "player_performances": list(lines),
    }  # fmt: skip


class FakeInterstat:
    """Answers by path, and None for anything else."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def get(self, path):
        self.asked.append(path)
        return self.answers.get(path)


def test_only_finished_games_are_kept_without_account_details():
    answer = {
        "games": {"game_2": game("2"), "game_1": game("1"), "game_3": game("3", status="In Progress")},
        "user": {"account": "Someone", "ip": "203.0.113.5"},
    }
    found = games.day_file(FakeInterstat({"game/mlb/2026-06-14,500": answer}), "mlb", DAY)

    assert [one["id"] for one in found] == ["1", "2"]
    assert b"Someone" not in games.pack(found, ()) and b"203.0.113.5" not in games.pack(found, ())


def test_a_day_without_games_is_empty():
    assert games.day_file(FakeInterstat({}), "mlb", DAY) == []


def test_playoff_games_come_from_the_bracket():
    bracket = {"bracket": {"a": {"games": [{"id": "1"}, {"id": "2"}]}, "b": {"games": [{"id": "3"}]}}}
    client = FakeInterstat({"bracket/mlb/2026": bracket})

    assert games.playoff_games(client, "mlb", 2026) == {"1", "2", "3"}
    assert games.playoff_games(client, "mlb", 2027) == set()

    first, second = games.unpack("mlb", games.pack([game("1"), game("9")], {"1", "2"}))
    assert (first.postseason, second.postseason) == (True, False)


def test_the_same_games_always_give_the_same_file():
    one = game("1", performance())
    assert games.pack([one], {"1"}) == games.pack([dict(reversed(one.items()))], ["1"])


def test_a_line_has_numbers_and_innings_as_outs():
    batting = performance(AB="4", H="2", **{"2B": "1"})
    pitching = performance("12", "8", "P", IP="5.2", SO="7", PIT="98")
    relief = performance("13", "8", "P", starter="N", IP="0.1")

    [found] = games.unpack("mlb", games.pack([game("1", batting, pitching, relief)], ()))

    first, second, third = found.lines
    assert (found.id, found.played_on, found.level) == ("1", DAY, "MLB")
    assert (first.player_id, first.team_id, first.role, first.perf_score) == ("11", "7", "batting", Decimal(1))
    assert (first.counts["AB"], first.counts["H"], first.counts["2B"], first.counts["HR"]) == (4, 2, 1, 0)
    assert (second.role, second.counts["OUTS"], second.counts["GS"], second.counts["PIT"]) == ("pitching", 17, 1, 98)
    assert (third.counts["OUTS"], third.counts["GS"]) == (1, 0)


@pytest.mark.parametrize(
    "league, home, level",
    [
        ("INT", "1", "AAA"),
        ("TEX", "1", "AA"),
        ("SAL", "1", "A+"),
        ("CAR", "1", "A"),
        ("SAL", "816", "A"),  # NatStat has Hickory in its old league
        ("", "794", "A+"),
        ("NEW", "1", ""),
    ],
)
def test_the_level_comes_from_the_league_unless_natstat_has_it_wrong(league, home, level):
    [found] = games.unpack("milb", games.pack([game("1", league=league, home=home)], ()))
    assert found.level == level


@pytest.mark.parametrize("line", [performance(kind="P", IP="5.3"), performance(AB="many"), {"player_type": "X"}])
def test_an_answer_in_another_form_is_refused(line):
    with pytest.raises(NatStatError, match="usual form"):
        games.unpack("mlb", games.pack([game("1", line)], ()))


def test_a_file_can_be_read_by_a_person():
    assert json.loads(games.pack([game("1")], {"1"})).keys() == {"games", "playoff_games"}
