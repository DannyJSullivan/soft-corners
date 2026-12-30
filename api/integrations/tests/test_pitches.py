import json
from datetime import date

import pytest

from integrations.natstat import pitches
from integrations.natstat.client import Client, NatStatError
from stats.ports import Pitch

DAY = date(2026, 6, 14)
KEY = "secret-key"


def pitch(batter="555", pitcher="777", result="X", x="100.5", y="170.25"):
    return {
        "batter": batter, "pitcher": pitcher, "result": result, "location": {"x": x, "y": y},
        # Both are wrong on purpose, because nothing may use them.
        "swung_at": "", "strike_zone": {"x": "1", "y": "1", "zone": "14"},
    }  # fmt: skip


def game(game_id, *rows, day="2026-06-14"):
    return {"game-code": game_id, "gameday": day, "home-code": "OAK"} | {str(n): row for n, row in enumerate(rows)}


def answer(*games):
    """What NatStat sends: its rows have another name than the endpoint, and it repeats the key."""
    return {
        "success": "1",
        "pitchfx-detail": {f"pitchfx-detail_{one['game-code']}": one for one in games} or [],
        "query": {"uri": f"https://api4.natst.at/{KEY}/pitchfx/mlb/2026-06-14"},
        "user": {"account": "Someone"},
        "meta": {"page": "1", "pages-total": "1", "results-max": "100", "ip": "203.0.113.5"},
    }


def client(*games):
    def fetch(url):
        assert url == f"https://api4.natst.at/{KEY}/pitchfx/mlb/2026-06-14"
        return json.dumps(answer(*games)).encode()

    return Client(KEY, fetch)


def test_only_finished_games_are_kept_without_the_key_or_account_details():
    found = pitches.day_file(client(game("2", pitch()), game("1", pitch()), game("3", pitch())), "mlb", DAY, {"1", "2"})

    assert [one["game-code"] for one in found] == ["1", "2"]
    for secret in (KEY, "Someone", "203.0.113.5"):
        assert secret.encode() not in pitches.pack(found)


def test_a_day_that_natstat_has_no_pitches_of_is_empty():
    # It says that this worked, and how many games there are, but sends an empty list.
    assert pitches.day_file(client(), "mlb", DAY, {"1"}) == []


def test_the_same_games_always_give_the_same_file():
    one = game("1", pitch(), pitch(result="B"))
    assert pitches.pack([one]) == pitches.pack([dict(reversed(one.items()))])


def test_a_pitch_has_mlb_ids_and_a_location():
    assert pitches.unpack(pitches.pack([game("1", pitch(), pitch("556", "778", "*B", "60", "20"))])) == [
        Pitch("1", "555", "777", "X", (100.5, 170.25)),
        Pitch("1", "556", "778", "*B", (60.0, 20.0)),
    ]


@pytest.mark.parametrize("x, y", [("0", "0"), ("", ""), ("0", "142.78"), ("437.06", "0")])
def test_natstat_writes_zero_for_a_location_it_does_not_have(x, y):
    [found] = pitches.unpack(pitches.pack([game("1", pitch(x=x, y=y))]))
    assert found.location is None


@pytest.mark.parametrize("row", [{"batter": "555"}, pitch(x="left"), pitch() | {"location": None}])
def test_an_answer_in_another_form_is_refused(row):
    with pytest.raises(NatStatError, match="usual form"):
        pitches.unpack(pitches.pack([game("1", row)]))
