"""An import that the tests of the services and the pages share."""

import json

import pytest

from importing import services
from people.ports import RegisterPerson, Roster, RosterPlayer
from people.services import load_register, load_rosters

# Made-up cards.
PAGE = """<h1>2025 Example Baseball Checklist</h1>
<h2>Base Set Checklist</h2><p>3 cards. Gold /50, Red /10</p>
<p>1 Ada Example - Springfield Owls 1st<br>2 Ben Sample - Springfeld Owls RC<br>3 Max New - ACL Owls</p>
<h2>Dual Autographs Checklist</h2><p>1 cards. /25</p>
<div>DA-1 Ada Example - Springfield Owls<br>Max New - FCL Owls</div>"""
ANSWER = {
    "release": "2025 Example Baseball",
    "sections": [
        {"section": 2, "action": "set", "name": "Base Set", "kind": "base", "stated_count": 3, "print_run": None,
         "parallels": [{"name": "Gold", "print_run": 50}, {"name": "Red", "print_run": 10, "only": ["1"]}]},
        {"section": 3, "action": "set", "name": "Dual Autographs", "kind": "autograph", "stated_count": 1,
         "print_run": 25},
    ],
}  # fmt: skip


@pytest.fixture
def rosters(db):
    load_register([RegisterPerson("1", "Ada Example"), RegisterPerson("2", "Ben Sample")])
    players = (RosterPlayer("n1", "1", "Ada Example"), RosterPlayer("n2", "2", "Ben Sample"))
    for season in (2024, 2025):
        load_rosters(
            "baseball", "natstat:milb", [Roster("7", "Springfield Owls", "Springfield Owls", season, players)]
        )


@pytest.fixture
def batch(rosters):
    """An import whose names are matched, with some teams and names left to decide."""
    batch = services.save_page(PAGE, "Example Site", category_id=1, source_url="https://example.com/x")
    services.label_page(batch.pk, json.dumps(ANSWER))
    services.match_names(batch.pk)
    return batch
