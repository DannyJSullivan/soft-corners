import io
import sys
from types import SimpleNamespace

import pytest
from django.core.management import CommandError, call_command

from importing.models import ImportBatch
from integrations.chadwick import register
from integrations.natstat import rosters
from people.models import Person, PersonTeamSeason
from people.ports import RegisterPerson, Roster, RosterPlayer

pytestmark = pytest.mark.django_db


def test_load_people(monkeypatch, capsys):
    monkeypatch.setattr(register, "people", lambda: [RegisterPerson("1", "Test Player")])

    call_command("load_people")

    assert "1 people added, 0 updated" in capsys.readouterr().out
    assert Person.objects.get().display_name == "Test Player"


def test_load_rosters_saves_each_season_and_lists_problems(monkeypatch, capsys, settings):
    settings.NATSTAT_KEY = "secret-key"
    players = (RosterPlayer("11", "1", "Test Player"), RosterPlayer("12", None, "Unknown Player"))
    monkeypatch.setattr(
        rosters, "rosters", lambda client, level, season: [Roster("7", "Club", "Club", season, players)]
    )

    call_command("load_rosters", "milb", "2024", "2025")

    out = capsys.readouterr().out
    assert "milb 2024: 1 roster rows, 1 teams and 1 people added" in out
    assert "milb 2025: 1 roster rows, 0 teams and 0 people added" in out
    assert "No MLB ID, so not saved: Unknown Player (12)" in out
    assert PersonTeamSeason.objects.count() == 2


def test_load_rosters_needs_a_key(settings):
    settings.NATSTAT_KEY = ""

    with pytest.raises(CommandError, match="NATSTAT_KEY is not set"):
        call_command("load_rosters", "mlb", "2024")


@pytest.fixture
def load_sheet(monkeypatch):
    def load(content):
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(content)))
        call_command("load_sheet", "Example Site")

    return load


def test_load_sheet_shows_what_was_saved_and_what_to_check(load_sheet, capsys):
    text = "\ufeffrelease: x\n## Base Set | base | 2 cards\nparallels: Gold /50\n1 José Example - Owls\n"

    load_sheet(text.encode())

    batch = ImportBatch.objects.get()
    assert (batch.source_name, batch.sheet[:8]) == ("Example Site", "release:")
    assert capsys.readouterr().out.splitlines() == [
        f"Import {batch.pk}: 1 sets, 1 cards and 2 card and parallel combinations, "
        "from 4 lines with 1 different names",
        "1 things to check",
        "  - line 2: Base Set: source says 2 cards, found 1",
    ]


@pytest.mark.parametrize("content, reason", [(b"", "no cards"), (b"\xff\xfe", "not a UTF-8 text file")])
def test_load_sheet_says_why_a_sheet_is_refused(load_sheet, content, reason):
    with pytest.raises(CommandError, match=reason):
        load_sheet(content)
