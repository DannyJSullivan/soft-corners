import gzip
from dataclasses import replace
from datetime import date

import pytest

from people.models import Franchise, FranchiseExternalId, Person, PersonExternalId, Team
from people.ports import RosterPlayer
from shared.errors import Refused
from stats.models import RawFile, StatLine, StatRole, StatSeason
from stats.ports import Game, GameLine, Pitch, SeasonLine
from stats.queries import database_size, get_seasons, newest_files, teams_on_two_levels
from stats.services import add_up_seasons, keep_file, save_games, save_seasons, save_swings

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
    with django_assert_max_num_queries(16):
        save(files, *(game(str(n), line()) for n in range(200)))
    assert StatLine.objects.count() == 200


# --- swings ----------------------------------------------------------------------------

INSIDE, OUTSIDE = (100.0, 170.0), (60.0, 170.0)


@pytest.fixture
def pitcher(club):
    someone = Person.objects.create(display_name="Test Pitcher")
    PersonExternalId.objects.create(person=someone, source="mlbam", external_id="777")
    PersonExternalId.objects.create(person=someone, source=SOURCE, external_id="17")
    return someone


@pytest.fixture
def played(files, player, pitcher):
    save(files, game("1", line(), line("17", role=StatRole.PITCHING, OUTS=3)))


def pitch(result="X", location=INSIDE, game_id="1", batter="555", thrown_by="777"):
    return Pitch(game_id, batter, thrown_by, result, location)


def count(files, *pitches, body=b"pitches"):
    return save_swings(keep_file(files, "natstat", "pitches", f"milb/{DAY}", body), SOURCE, pitches)


def swings():
    return dict(StatLine.objects.order_by("role").values_list("role", "swings"))


def test_a_pitch_counts_for_the_batter_and_the_pitcher(files, played):
    report = count(files, pitch("S"), pitch("X", OUTSIDE), pitch("B", OUTSIDE), pitch("F", None))

    expected = {"ZP": 1, "ZS": 1, "OP": 2, "OS": 1, "OC": 1}
    assert swings() == {"batting": expected, "pitching": expected}
    assert (report.games, report.pitches, report.skipped, report.changed, report.without_line) == (1, 4, 1, 2, 0)
    assert keep_file(files, "natstat", "pitches", f"milb/{DAY}", b"pitches") is None


def test_counting_pitches_again_changes_only_what_differs(files, played):
    count(files, pitch("S"), pitch("S"))
    assert count(files, pitch("S"), pitch("S"), body=b"same").changed == 0

    # The batter's own pitches are gone from the corrected file.
    report = count(files, pitch("S", batter="999"), pitch("S", batter="999"), body=b"corrected")

    assert (report.changed, report.without_line) == (1, 1)
    assert swings() == {"batting": None, "pitching": {"ZP": 2, "ZS": 2}}


def test_players_without_a_line_are_counted_and_get_none(files, played, club):
    known = Person.objects.create(display_name="Walked Once")
    PersonExternalId.objects.create(person=known, source="mlbam", external_id="556")

    report = count(files, pitch("B", batter="556"), pitch("B", batter="unknown"), pitch("B", game_id="2"))

    assert (report.changed, report.without_line) == (1, 4)
    assert StatLine.objects.count() == 2


def test_games_of_another_level_or_file_keep_their_swings(files, played, player, club):
    save(files, game("2", line()), body=b"next")
    count(files, pitch(), pitch(game_id="2"))
    other = {"played_on": DAY, "level": "MLB", "role": "batting", "stats": {}, "swings": {"ZP": 9}}
    StatLine.objects.create(person=player, source="natstat:mlb", game_id="1", **other)

    count(files, pitch("S"), body=b"only game 1")

    lines = StatLine.objects.filter(role="batting").values_list("source", "game_id", "swings")
    assert set((source, game_id, tuple(found)) for source, game_id, found in lines) == {
        (SOURCE, "1", ("ZP", "ZS")),
        (SOURCE, "2", ("ZC", "ZP", "ZS")),
        ("natstat:mlb", "1", ("ZP",)),
    }


def test_a_corrected_box_score_keeps_the_swings(files, played):
    count(files, pitch())
    before = swings()

    corrected = game("1", line(AB=5), line("17", role=StatRole.PITCHING, OUTS=4))
    assert counts(save(files, corrected, body=b"corrected")) == (0, 2, 0)

    assert swings() == before
    # No line is new, so there is nothing to count again.
    assert newest_files("pitches")[0].processed_at


def test_a_new_line_makes_the_pitches_wait_to_be_counted_again(files, played):
    count(files, pitch("S", batter="555"))
    StatLine.objects.filter(role="batting").delete()

    save(files, game("1", line(), line("17", role=StatRole.PITCHING, OUTS=3)), body=b"corrected")

    assert swings()["batting"] is None
    file = keep_file(files, "natstat", "pitches", f"milb/{DAY}", b"pitches")
    assert save_swings(file, SOURCE, [pitch("S")]).changed == 1
    assert swings()["batting"] == {"ZP": 1, "ZS": 1}


def test_swings_stop_before_the_database_is_full(files, played, monkeypatch):
    monkeypatch.setattr("stats.services.STOP_AT", 1)
    with pytest.raises(Refused, match=f"The file of milb/{DAY} is kept"):
        count(files, pitch())
    assert newest_files("pitches")[0].processed_at is None


def test_a_day_of_pitches_takes_the_same_queries_however_many(files, player, pitcher, django_assert_num_queries):
    save(files, *(game(str(n), line(), line("17", role=StatRole.PITCHING, OUTS=3)) for n in range(100)))
    file = keep_file(files, "natstat", "pitches", f"milb/{DAY}", b"pitches")

    # The size, the players, the lines and the file, and the start and end of the transaction.
    with django_assert_num_queries(6):
        report = save_swings(file, SOURCE, [pitch(game_id=str(n)) for n in range(100)])
    assert report.changed == 200


def test_swings_are_added_up_and_survive_beside_retrosheet(files, played, player, pitcher):
    regular = game("2", line(), line("17", role=StatRole.PITCHING, OUTS=3), level="MLB")
    save(files, regular, game("3", line(), level="MLB", postseason=True), body=b"next")
    count(files, pitch("S"), pitch("X", OUTSIDE), *(pitch("S", game_id=str(n)) for n in (2, 2, 3)))
    for person, role in ((player, "batting"), (pitcher, "pitching")):
        club = StatLine.objects.first().team
        about = {"season": 2026, "level": "MLB", "team": club, "role": role, "games": 1}
        StatSeason.objects.create(person=person, source="retrosheet", stats={"SO": 2}, **about)

    add_up_seasons({2026})

    minors, majors = get_seasons(player.pk)
    assert minors.counts == {"AB": 4, "H": 1, "ZP": 1, "ZS": 1, "OP": 1, "OS": 1, "OC": 1}
    assert majors.counts == {"SO": 2, "ZP": 2, "ZS": 2}  # without the playoff game
    assert [season.counts for season in get_seasons(pitcher.pk)] == [
        {"OUTS": 3, "ZP": 1, "ZS": 1, "OP": 1, "OS": 1, "OC": 1},
        {"SO": 2, "ZP": 2, "ZS": 2},
    ]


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


# --- seasons from Retrosheet -----------------------------------------------------------


@pytest.fixture
def old_player(person):
    PersonExternalId.objects.create(person=person, source="retro", external_id="playt101")
    return person


def season_line(player_id="playt101", team="Test Club", role=StatRole.BATTING, games=3, partial=(), **counts):
    return SeasonLine(player_id, team, role, games, counts or {"AB": 9, "HR": 0}, partial)


def save_season(team, *lines, season=1973, **teams):
    return save_seasons("retrosheet", "retro", season, lines, {"Test Club": team.pk} | teams)


def test_a_season_is_saved_once(team, old_player):
    lines = season_line(), season_line(role=StatRole.PITCHING, OUTS=9, ER=1, partial=("ER", "SO"))
    assert counts(save_season(team, *lines)) == (2, 0, 0)
    before = list(StatSeason.objects.order_by("pk").values())

    assert counts(save_season(team, *lines)) == (0, 0, 0)

    assert list(StatSeason.objects.order_by("pk").values()) == before
    batting, pitching = StatSeason.objects.order_by("role")
    assert (batting.person, batting.team, batting.season, batting.level) == (old_player, team, 1973, "MLB")
    assert (batting.source, batting.games, batting.stats) == ("retrosheet", 3, {"AB": 9})
    assert pitching.stats == {"OUTS": 9, "ER": 1, "partial": ["ER", "SO"]}


def test_a_new_file_corrects_and_removes(team, old_player):
    other = Team.objects.create(franchise=team.franchise, name="Other", first_year=1901)
    save_season(team, season_line(), season_line(team="Other"), Other=other.pk)
    save_season(team, season_line(), season=1974)
    same = {"person": old_player, "season": 1973, "level": "MLB", "team": team, "role": "batting", "games": 1}
    natstat = StatSeason.objects.create(source="natstat", stats={}, **same)

    assert counts(save_season(team, season_line(AB=10))) == (0, 1, 1)

    assert set(StatSeason.objects.values_list("source", "season", "team")) == {
        ("retrosheet", 1973, team.pk),
        ("retrosheet", 1974, team.pk),
        ("natstat", 1973, team.pk),
    }
    natstat.refresh_from_db()
    assert natstat.stats == {}
    assert counts(save_season(team)) == (0, 0, 1)


def test_someone_we_do_not_have_is_reported(team, old_player):
    stranger = season_line("nobod101")

    report = save_season(team, stranger, season_line())

    assert (report.added, report.unknown) == (1, [stranger])


def test_seasons_stop_before_the_database_is_full(team, old_player, monkeypatch):
    monkeypatch.setattr("stats.services.STOP_AT", 1)

    with pytest.raises(Refused, match="game stats stop at"):
        save_season(team, season_line())
    assert not StatSeason.objects.exists()


def test_a_season_takes_the_same_queries_however_long(team, old_player, django_assert_num_queries):
    people = Person.objects.bulk_create(Person(display_name=f"Player {n}") for n in range(300))
    PersonExternalId.objects.bulk_create(
        PersonExternalId(person=someone, source="retro", external_id=f"p{n}") for n, someone in enumerate(people)
    )

    with django_assert_num_queries(3):
        save_season(team, *(season_line(f"p{n}") for n in range(300)))
    assert StatSeason.objects.count() == 300


# --- both sources ----------------------------------------------------------------------


@pytest.fixture
def add(old_player, team):
    def add(source, season=2026, level="MLB", role="batting", games=1, team=team, **stats):
        about = {"season": season, "level": level, "role": role, "games": games, "team": team}
        StatSeason.objects.create(person=old_player, source=source, stats=stats, **about)

    return add


def test_retrosheet_counts_and_natstat_adds_what_it_lacks(add, old_player):
    add("natstat", role="pitching", games=30, OUTS=500, SO=200, ER=3, PIT=2900, INHR=4)
    # Its zero earned runs aren't stored, and must not become NatStat's three.
    add("retrosheet", role="pitching", games=31, OUTS=503, SO=201, partial=["SO"])

    [season] = get_seasons(old_player.pk)

    assert (season.games, season.partial) == (31, {"SO"})
    assert season.counts == {"OUTS": 503, "SO": 201, "PIT": 2900, "INHR": 4}


def test_natstat_counts_where_retrosheet_has_nothing(add, old_player):
    add("retrosheet", season=2025, AB=500)
    add("natstat", season=2025, AB=480)
    add("natstat", season=2025, level="AAA", AB=20)
    add("natstat", season=2026, AB=300, H=90)

    seasons = get_seasons(old_player.pk)

    assert [(s.season, s.level, s.counts) for s in seasons] == [
        (2025, "AAA", {"AB": 20}),
        (2025, "MLB", {"AB": 500}),
        (2026, "MLB", {"AB": 300, "H": 90}),
    ]


def test_a_row_that_only_natstat_has_does_not_count_beside_retrosheet(add, old_player):
    add("retrosheet", role="pitching", OUTS=3)
    add("natstat", role="pitching", OUTS=3, PIT=15)
    add("natstat", role="batting", games=60)  # a pitcher who never batted

    [season] = get_seasons(old_player.pk)

    assert (season.role, season.counts) == ("pitching", {"OUTS": 3, "PIT": 15})


def test_a_traded_player_has_a_season_for_each_team(add, old_player, team):
    club = Franchise.objects.create(category=team.franchise.category, name="Second Club")
    second = Team.objects.create(franchise=club, name="Second Club", first_year=1901)
    renamed = Team.objects.create(franchise=club, name="Third Name", first_year=2026)
    for source, name in (("retrosheet", second), ("natstat", renamed)):
        add(source, role="pitching", OUTS=1, PIT=5)
        add(source, role="pitching", team=name, OUTS=2, PIT=6)

    seasons = get_seasons(old_player.pk)

    assert [(s.team, s.counts) for s in seasons] == [
        ("Second Club", {"OUTS": 2, "PIT": 6}),
        ("Test Club", {"OUTS": 1, "PIT": 5}),
    ]


def test_a_long_career_is_one_query(add, old_player, django_assert_num_queries):
    for season in range(1990, 2015):
        add("retrosheet", season=season, AB=1)
    with django_assert_num_queries(1):
        assert len(get_seasons(old_player.pk)) == 25
