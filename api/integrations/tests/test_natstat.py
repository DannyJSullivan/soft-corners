import json
from datetime import date
from urllib.error import URLError

import pytest

from integrations.natstat.client import Client, NatStatError
from integrations.natstat.rosters import rosters

KEY = "secret-key"


def page(endpoint, rows, number=1, pages=1):
    meta = {"page": str(number), "pages-total": str(pages), "results-max": "100"}
    return {"success": "1", endpoint: rows, "meta": meta}


def client(answers):
    """Answers only the exact addresses a test expects."""

    def fetch(url):
        return json.dumps(answers[url.removeprefix(f"https://api4.natst.at/{KEY}/")]).encode()

    return Client(KEY, fetch)


def player(**changes):
    return {"id": "11", "name": "Test Player", "code": "555", "date-of-birth": "2004-11-06"} | changes


def test_a_roster_has_ids_birth_dates_and_the_name_the_team_had():
    answers = {
        "teamcodes/milb/_": page(
            "teamcodes",
            {"a": {"code": "NEW", "aka": [{"name": "Old Name", "start": "1900", "end": "2025"}]}},
        ),
        "teams/milb/2024": page("teams", {"a": {"id": "7", "code": "NEW", "full-name": "New Name"}}),
        # A plain comma: NatStat refuses %2C.
        "players/milb/NEW,2024": page("players", {"a": player(), "b": player(id="12", code="")}),
    }

    [found] = rosters(client(answers), "milb", 2024)

    assert (found.team_id, found.team_name, found.franchise_name) == ("7", "Old Name", "New Name")
    first, second = found.players
    assert (first.source_id, first.mlb_id, first.birth_date) == ("11", "555", date(2004, 11, 6))
    assert second.mlb_id is None


def test_a_team_that_did_not_exist_has_no_players():
    answers = {
        "teamcodes/mlb/_": page("teamcodes", {}),
        "teams/mlb/1990": page("teams", {"a": {"id": "7", "code": "ARI", "full-name": "Arizona"}}),
        "players/mlb/ARI,1990": page("players", []),
    }

    [found] = rosters(client(answers), "mlb", 1990)

    assert found.players == ()


def test_every_page_is_read():
    answers = {
        "teams/milb/2024": page("teams", {"a": {"id": "1"}}, 1, 3),
        "teams/milb/2024/100": page("teams", {"b": {"id": "2"}}, 2, 3),
        "teams/milb/2024/200": page("teams", {"c": {"id": "3"}}, 3, 3),
    }

    assert [row["id"] for row in client(answers).rows("teams", "milb", 2024)] == ["1", "2", "3"]


@pytest.mark.parametrize(
    "fetch",
    [
        lambda url: (_ for _ in ()).throw(URLError(f"could not open {url}")),
        lambda url: json.dumps({"success": "0", "error": {"message": f"bad address {url}"}}).encode(),
        lambda url: b"<html>not JSON</html>",
    ],
)
def test_an_error_never_shows_the_key(fetch):
    with pytest.raises(NatStatError) as raised:
        list(Client(KEY, fetch).rows("teams", "milb", 2024))

    assert "teams/milb/2024" in str(raised.value)
    assert KEY not in str(raised.value)
    # A log would print the first error too, unless it is held back.
    assert raised.value.__context__ is None or raised.value.__suppress_context__


def test_a_missing_key_is_explained():
    with pytest.raises(NatStatError, match="NATSTAT_KEY is not set"):
        Client("")
