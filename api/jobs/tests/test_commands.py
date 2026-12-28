import pytest
from django.core.management import CommandError, call_command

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
