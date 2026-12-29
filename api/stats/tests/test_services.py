import gzip
from dataclasses import replace
from datetime import date

import pytest

from people.models import Franchise, FranchiseExternalId, Person, PersonExternalId, Team
from people.ports import RosterPlayer
from stats.models import RawFile, StatLine, StatRole, StatSeason
from stats.ports import Game, GameLine
from stats.queries import database_size, newest_files, teams_on_two_levels
from stats.services import add_up_seasons, keep_file, save_games

pytestmark = pytest.mark.django_db
SOURCE = "natstat:milb"
DAY = date(2026, 6, 14)


class Files(dict):
    save_file = dict.__setitem__


@pytest.fixture
def files():
    return Files()


@pytest.fixture
def club(team):
    FranchiseExternalId.objects.create(franchise=team.franchise, source=SOURCE, external_id="7")
    return team


@pytest.fixture
def player(person):
    PersonExternalId.objects.create(person=person, source="mlbam", external_id="555")
    PersonExternalId.objects.create(person=person, source=SOURCE, external_id="11")
    return person


def line(player_id="11", team_id="7", role=StatRole.BATTING, **counts):
    return GameLine(player_id, f"Player {player_id}", team_id, role, counts or {"AB": 4, "H": 1, "HR": 0})


def game(game_id, *lines, day=DAY, level="AA", postseason=False):
    return Game(game_id, day, level, postseason, lines)


def save(files, *games, body=b"answer", find=lambda source_id: None):
    file = keep_file(files, "natstat", "games", f"milb/{DAY}", body)
    return save_games(file, SOURCE, games, find)


def counts(report):
    return report.added, report.changed, report.removed


# --- files -----------------------------------------------------------------------------


def test_an_answer_is_saved_once(files):
    file = keep_file(files, "natstat", "games", "mlb/2026-06-14", b"one")
    assert gzip.decompress(files[file.storage_key]) == b"one"

    # Its lines aren't saved yet, so there is still something to do.
    assert keep_file(files, "natstat", "games", "mlb/2026-06-14", b"one") == file
    save_games(file, SOURCE, [], None)
    assert keep_file(files, "natstat", "games", "mlb/2026-06-14", b"one") is None
    assert (len(files), RawFile.objects.count()) == (1, 1)


def test_a_corrected_answer_is_kept_beside_the_first_and_can_change_back(files):
    for body in (b"one", b"two"):
        save(files, body=body)
    assert (len(files), len(newest_files("games"))) == (2, 1)

    back = keep_file(files, "natstat", "games", f"milb/{DAY}", b"one")
    assert back and back.processed_at is None
    assert newest_files("games") == [back]
    assert RawFile.objects.count() == 2


# --- lines -----------------------------------------------------------------------------


def test_lines_are_saved_once_without_zeros(files, club, player):
    batting, pitching = line(), line(role=StatRole.PITCHING, OUTS=3, H=0)

    assert counts(save(files, game("1", batting, pitching))) == (2, 0, 0)
    first = StatLine.objects.get(role="batting")
    assert (first.person, first.team, first.level, first.stats) == (player, club, "AA", {"AB": 4, "H": 1})

    assert counts(save(files, game("1", batting, pitching), body=b"another")) == (0, 0, 0)
    assert StatLine.objects.get(role="batting").pk == first.pk


def test_a_correction_changes_and_removes_lines(files, club, player):
    save(files, game("1", line(), line(role=StatRole.PITCHING, OUTS=3)), game("2", line()))

    report = save(files, game("1", line(AB=4, H=2)), body=b"corrected")

    assert counts(report) == (0, 1, 1)
    assert StatLine.objects.get(game_id="1").stats == {"AB": 4, "H": 2}
    assert StatLine.objects.filter(game_id="2").exists()  # the corrected file says nothing about it


def test_an_unknown_player_is_linked_on_the_mlb_id_never_on_the_name(files, club, player):
    asked = []

    def find(source_id):
        asked.append(source_id)
        mlb_id = {"12": "555", "13": "777"}[source_id]
        return RosterPlayer(source_id, mlb_id, player.display_name)

    PersonExternalId.objects.filter(source=SOURCE).delete()
    assert counts(save(files, game("1", line("12"), line("13")), find=find)) == (2, 0, 0)

    assert StatLine.objects.filter(person=player).count() == 1
    assert Person.objects.count() == 2  # the same name with another MLB ID is somebody else
    save(files, game("2", line("12"), line("13")), body=b"next", find=find)
    assert asked == ["12", "13"]  # each one only once


@pytest.mark.parametrize(
    "changed, problem",
    [
        (game("1", line(), line("99")), "Player 99 (99) has no MLB ID"),
        (game("1", line(), line(team_id="70", role=StatRole.PITCHING)), "Team 70 is unknown"),
        (game("1", line(), line()), "under two IDs"),
    ],
)
def test_a_line_that_cannot_be_saved_is_reported_and_the_file_waits(files, club, player, changed, problem):
    report = save(files, changed)

    assert report.added == 1
    assert problem in report.problems[0]
    assert RawFile.objects.get().processed_at is None


def test_a_game_without_a_level_waits(files, club, player):
    report = save(files, game("1", line(), level=""))
    assert (report.added, report.problems) == (0, ["Game 1 has no known level"])


def test_a_team_is_the_one_with_the_name_it_had_that_year(files, club, player):
    club.last_year = 2025
    club.save()
    renamed = Team.objects.create(franchise=club.franchise, name="New Name", first_year=2026)

    save(files, game("1", line()), game("2", line(), day=date(2025, 6, 14)))

    assert dict(StatLine.objects.values_list("game_id", "team")) == {"1": renamed.pk, "2": club.pk}


def test_the_number_of_queries_does_not_grow_with_the_games(files, club, player, django_assert_max_num_queries):
    with django_assert_max_num_queries(15):
        save(files, *(game(str(n), line()) for n in range(200)))
    assert StatLine.objects.count() == 200


# --- seasons ---------------------------------------------------------------------------


def test_a_season_adds_up_games_without_the_playoffs(files, club, player):
    save(
        files,
        game("1", line(AB=4, H=2, SB=1)),
        game("2", line(AB=3, HR=1, H=1)),
        game("3", line(AB=5), level="AAA"),
        game("4", line(AB=9), postseason=True),
        game("5", line(AB=9), day=date(2025, 9, 1)),
    )

    add_up_seasons({2026})

    rows = {row.level: row for row in StatSeason.objects.all()}
    assert rows.keys() == {"AA", "AAA"}
    assert (rows["AA"].games, rows["AA"].stats) == (2, {"AB": 7, "H": 3, "HR": 1, "SB": 1})
    assert (rows["AA"].season, rows["AA"].source, rows["AA"].team) == (2026, "natstat", club)


def test_a_game_without_any_count_is_still_a_game(files, club, player):
    save(files, game("1", line(AB=0)))
    add_up_seasons({2026})
    assert StatSeason.objects.values_list("games", "stats").get() == (1, {})


def test_adding_up_again_corrects_and_removes(files, club, player):
    other = {"person": player, "season": 2026, "level": "MLB", "role": "batting", "games": 1, "stats": {}}
    kept = StatSeason.objects.create(source="retrosheet", **other)
    save(files, game("1", line()), game("2", line(), level="AAA"))
    add_up_seasons({2026})
    first = StatSeason.objects.get(level="AA")

    save(files, game("1", line(AB=5)), game("2"), body=b"corrected")
    add_up_seasons({2026})

    assert set(StatSeason.objects.values_list("pk", flat=True)) == {kept.pk, first.pk}
    first.refresh_from_db()
    assert first.stats == {"AB": 5}


def test_a_team_on_two_levels_is_found(files, club, player):
    save(files, game("1", line()), game("2", line(), level="AAA"))
    add_up_seasons({2026})
    assert teams_on_two_levels(2026) == ["Test Club"]

    StatLine.objects.filter(game_id="2").delete()
    add_up_seasons({2026})
    assert teams_on_two_levels(2026) == []


def test_another_level_has_players_and_teams_of_its_own(files, club, player):
    file = keep_file(files, "natstat", "games", f"mlb/{DAY}", b"answer")
    report = save_games(file, "natstat:mlb", [game("1", line())], lambda source_id: None)
    assert "Team 7 is unknown" in report.problems[0]
    assert Franchise.objects.count() == 1


def test_a_player_moves_to_another_game_id_only_with_the_file(files, club, player):
    save(files, game("1", line()))
    moved = replace(game("1", line()), played_on=date(2026, 6, 15))
    assert counts(save(files, moved, body=b"moved")) == (0, 1, 0)
    assert StatLine.objects.get().played_on == date(2026, 6, 15)


def test_the_size_of_the_database():
    assert database_size() > 1_000_000
