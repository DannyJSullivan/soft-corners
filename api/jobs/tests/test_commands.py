import io
import sys
from types import SimpleNamespace

import pytest
from django.core.management import CommandError, call_command

from importing.models import ImportBatch, ImportName
from importing.services import save_sheet
from integrations.chadwick import register
from integrations.natstat import rosters
from integrations.retrosheet import seasons
from people.models import Person, PersonTeamSeason
from people.ports import RegisterPerson, Roster, RosterPlayer
from people.services import load_register, load_rosters
from stats.models import StatSeason
from stats.ports import SeasonLine, StatRole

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


@pytest.fixture
def import_id():
    players = (RosterPlayer("11", "1", "Ada Example"), RosterPlayer("12", "2", "Ben Sample"))
    for season in (2024, 2025):
        load_rosters("baseball", "natstat:milb", [Roster("7", "Owls", "Owls", season, players)])
    sheet = "release: 2025 x\n## Base Set | base\n1 Ada Example - Owls\n2 Ben Sample - ACL Owls\n3 Cy Tester - Owls"
    return save_sheet(sheet, "Example Site").pk


def test_match_names_reports_and_lists_what_to_decide(import_id, capsys):
    call_command("match_names", import_id)

    ben, cy = ImportName.objects.filter(decision="pending").order_by("pk")
    person = Person.objects.get(display_name="Ben Sample")
    assert capsys.readouterr().out.splitlines() == [
        f"Import {import_id}: 1 names linked, 0 confirmed by you, 1 to review and 1 not found",
        "",
        "The name is known, but there is no roster for a team with that name (1)",
        f"  name {ben.pk}: Ben Sample - ACL Owls",
        f"    person {person.pk}: Ben Sample, born unknown, played ? to ?, Owls 2024, 2025",
        "",
        "Not found (1)",
        f"  name {cy.pk}: Cy Tester - Owls",
    ]


def test_confirm_name_saves_the_answer(import_id, capsys):
    call_command("match_names", import_id)
    name = ImportName.objects.get(printed_name="Ben Sample")
    person = Person.objects.get(display_name="Ben Sample")
    capsys.readouterr()

    call_command("confirm_name", name.pk, person.pk)

    assert capsys.readouterr().out == "Ben Sample - ACL Owls is Ben Sample\n"
    name.refresh_from_db()
    assert name.person == person


def test_a_card_without_a_team_has_its_own_reason(capsys):
    players = (RosterPlayer("12", "2", "Ben Sample"),)
    for season in (2024, 2025):
        load_rosters("baseball", "natstat:milb", [Roster("7", "Owls", "Owls", season, players)])
    sheet = "release: 2025 x\n## A | base\n1 Ben Sample - no team\n2 Ben Sample - ACL Owls"
    call_command("match_names", save_sheet(sheet, "Example Site").pk)

    out = capsys.readouterr().out
    assert "for a team with that name (1)\n" in out and "shows no team to check it against (1)\n" in out
    name = ImportName.objects.get(printed_team="")
    assert f"  name {name.pk}: Ben Sample - no team\n" in out

    call_command("confirm_name", name.pk, Person.objects.get().pk)
    assert capsys.readouterr().out == "Ben Sample - no team is Ben Sample\n"


def test_check_names_links_to_the_players_own_page(import_id, capsys):
    call_command("match_names", import_id)
    capsys.readouterr()

    call_command("check_names", import_id)

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("1. Ada Example - Owls (name ")
    assert lines[2].strip() == "https://www.milb.com/player/1"


@pytest.mark.parametrize("command", [["match_names", 999], ["confirm_name", 999, 1]])
def test_the_name_commands_say_what_is_wrong(command):
    with pytest.raises(CommandError, match="There is no"):
        call_command(*command)


@pytest.fixture
def retrosheet(monkeypatch):
    lines = [
        SeasonLine("ryann001", "California Angels", StatRole.PITCHING, 41, {"SO": 383}),
        SeasonLine("nobod101", "California Angels", StatRole.PITCHING, 1, {"OUTS": 3}),
        SeasonLine("nobod101", "California Angels", StatRole.BATTING, 1, {"AB": 1}),
    ]
    monkeypatch.setattr(seasons, "seasons", lambda folder: [(1973, lines)])
    monkeypatch.setattr(seasons, "names", lambda folder: {"nobod101": "No Body"})
    load_register([RegisterPerson("121597", "Nolan Ryan", retrosheet_id="ryann001")])


def test_load_retrosheet_saves_seasons_and_names_who_is_missing(retrosheet, tmp_path, capsys):
    call_command("load_retrosheet", str(tmp_path))

    assert capsys.readouterr().out.splitlines() == [
        "1973: 1 added, 0 changed, 0 removed",
        "1 season totals are up to date",
        "Not saved: 1 seasons of 1 people that load_people doesn't have",
        "  No Body (nobod101): 1973 California Angels",
    ]
    season = StatSeason.objects.get()
    assert (season.source, season.team.name, season.stats) == ("retrosheet", "California Angels", {"SO": 383})

    call_command("load_retrosheet", str(tmp_path))
    assert capsys.readouterr().out.splitlines()[0] == "1 season totals are up to date"


def test_load_retrosheet_downloads_the_files_and_deletes_them(retrosheet, monkeypatch):
    folders = []
    monkeypatch.setattr(seasons, "download", folders.append)

    call_command("load_retrosheet")

    assert StatSeason.objects.count() == 1
    assert not folders[0].exists()


def test_load_retrosheet_needs_the_files(tmp_path):
    with pytest.raises(CommandError, match="batting.zip"):
        call_command("load_retrosheet", str(tmp_path))
