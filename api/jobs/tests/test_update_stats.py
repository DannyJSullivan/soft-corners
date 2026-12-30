from datetime import date
from types import SimpleNamespace

import pytest
from django.core.management import CommandError, call_command

from integrations.natstat.client import NatStatError
from integrations.tests.test_games import FakeInterstat, game, performance
from integrations.tests.test_pitches import game as thrown
from integrations.tests.test_pitches import pitch
from jobs import update_stats
from people.models import Person
from people.ports import Roster, RosterPlayer
from people.services import load_rosters
from shared.errors import Refused
from stats import queries, services
from stats.models import RawFile, StatLine, StatSeason

DAY = date(2026, 6, 14)
MLB, MINORS = "game/mlb/2026-06-14,500", "game/milb/2026-06-14,500"


class Files(dict):
    save_file = dict.__setitem__

    def read(self, name):
        return SimpleNamespace(body=self[name]) if name in self else None

    def size(self):
        return 2_340_000


SIZES = "The database has 779 of 800 MB, and the raw files have 2.3 MB"


class NoClient:
    def rows(self, *asked):
        raise AssertionError(f"API v4 was asked for {asked}")


class Pitches:
    """API v4 with the pitches of each level, and nothing else."""

    def __init__(self, **games):
        self.games, self.asked = games, []

    def rows(self, endpoint, level, *values):
        assert endpoint == "pitchfx"
        self.asked.append((level, *values))
        return iter(self.games.get(level, ()))


NONE = ["mlb/2026-06-14: NatStat has no pitches of 1 games", "milb/2026-06-14: NatStat has no pitches of 1 games"]


@pytest.fixture
def files():
    return Files()


@pytest.fixture(autouse=True)
def database(monkeypatch):
    """Lets a test say how full the database is."""
    database = SimpleNamespace(size=779_000_000)
    monkeypatch.setattr(queries, "database_size", lambda: database.size)
    monkeypatch.setattr(services, "database_size", lambda: database.size)
    return database


@pytest.fixture
def rosters(db):
    for level in ("mlb", "milb"):
        players = tuple(RosterPlayer(str(n), f"55{n}", f"Test Player {n}") for n in (11, 12))
        load_rosters("baseball", f"natstat:{level}", [Roster("7", f"Club {level}", f"Club {level}", 2026, players)])


def answers():
    return {
        MLB: {"games": {"a": game("1", performance(AB="4"), performance("12", kind="P", IP="9.0"))}},
        MINORS: {"games": {"a": game("1", performance(AB="3"), league="TEX")}},
        "bracket/mlb/2026": None,
    }


def run(days, interstat, files, client=None):
    return list(update_stats.update(days, interstat, client or Pitches(), files))


def everything():
    fields = ("person", "game_id", "level", "team", "role", "stats", "swings", "perf_score", "postseason")
    seasons = ("person", "season", "level", "team", "role", "games", "stats")
    return (
        list(StatLine.objects.order_by(*fields[:5]).values_list("source", "played_on", *fields)),
        list(StatSeason.objects.order_by(*seasons[:5]).values_list(*seasons)),
    )


def test_a_day_without_games_never_wakes_the_database(files):
    # Without the django_db mark, any query fails this test.
    finished = {MLB: {"games": {"a": game("1", status="Scheduled")}}}
    interstat = FakeInterstat(finished)

    assert run([DAY], interstat, files, NoClient()) == []
    assert interstat.asked == [MLB, MINORS]
    assert files == {}


def test_loading_a_day_twice_adds_nothing(rosters, files):
    assert run([DAY], FakeInterstat(answers()), files) == [
        "mlb/2026-06-14: 1 games, 2 lines. 2 added, 0 changed, 0 removed",
        "milb/2026-06-14: 1 games, 1 lines. 1 added, 0 changed, 0 removed",
        *NONE,
        SIZES,
    ]
    before = everything()
    assert [len(rows) for rows in before] == [3, 3]

    assert run([DAY], FakeInterstat(answers()), files) == [*NONE, SIZES]
    assert everything() == before
    assert (len(files), RawFile.objects.count()) == (2, 2)


def day_of_pitches():
    return Pitches(
        mlb=[thrown("1", pitch("5511", "5512"), pitch("5511", "5512", "S", "0", "0")), thrown("still playing", pitch())],
        milb=[thrown("1", pitch("5511", "999", "B"))],
    )


def test_a_run_counts_the_swings_of_finished_games(rosters, files):
    client = day_of_pitches()

    said = run([DAY], FakeInterstat(answers()), files, client)

    assert said[2:] == [
        "mlb/2026-06-14: 2 pitches of 1 games, 1 without a location. 2 lines changed, 0 players have no line",
        "milb/2026-06-14: 1 pitches of 1 games, 0 without a location. 1 lines changed, 1 players have no line",
        SIZES,
    ]
    assert client.asked == [("mlb", DAY), ("milb", DAY)]
    assert sorted(StatLine.objects.values_list("source", "role", "swings"), key=str) == [
        ("natstat:milb", "batting", {"ZP": 1}),
        ("natstat:mlb", "batting", {"ZP": 1, "ZS": 1, "ZC": 1}),
        ("natstat:mlb", "pitching", {"ZP": 1, "ZS": 1, "ZC": 1}),
    ]
    assert StatSeason.objects.get(level="MLB", role="pitching").stats == {"OUTS": 27, "GS": 1, "ZP": 1, "ZS": 1, "ZC": 1}

    before = everything()
    assert run([DAY], FakeInterstat(answers()), files, day_of_pitches()) == [SIZES]
    assert everything() == before
    assert (len(files), RawFile.objects.count()) == (4, 4)


def test_a_problem_with_pitches_never_costs_a_game(rosters, files):
    class Fails:
        def rows(self, *asked):
            raise NatStatError("pitchfx/mlb/2026-06-14: timed out")

    with pytest.raises(NatStatError, match="timed out"):
        run([DAY], FakeInterstat(answers()), files, Fails())
    assert (StatLine.objects.count(), StatSeason.objects.count()) == (3, 3)


def test_pitches_of_earlier_days_are_loaded_without_interstat(rosters, files):
    run([DAY], FakeInterstat(answers()), files)
    client = day_of_pitches()

    said = list(update_stats.load_pitches({DAY, date(2026, 6, 15)}, client, files))

    assert (len(said), said[-1]) == (3, SIZES)
    assert set(client.asked) == {("mlb", DAY), ("milb", DAY)}  # nobody played on the 15th
    assert StatLine.objects.filter(swings__isnull=True).count() == 0
    assert StatSeason.objects.get(level="AA").stats == {"AB": 3, "ZP": 1}


def test_a_player_who_gets_a_line_later_gets_the_swings_too(rosters, files):
    found = answers()
    [day] = found[MLB]["games"].values()
    late = day["player_performances"].pop()
    run([DAY], FakeInterstat(found), files, day_of_pitches())
    day["player_performances"].append(late)

    run([DAY], FakeInterstat(found), files, day_of_pitches())

    assert StatLine.objects.filter(swings__isnull=True).count() == 0


def test_deleted_rows_come_back_the_same_from_the_files(rosters, files):
    run([DAY], FakeInterstat(answers()), files, day_of_pitches())
    before = everything()
    StatLine.objects.all().delete()
    StatSeason.objects.all().delete()

    assert len(list(update_stats.rebuild({DAY}, NoClient(), files))) == 5

    assert everything() == before


def test_the_days_before_a_failure_are_added_up(rosters, files):
    class Fails(FakeInterstat):
        def get(self, path):
            if "2026-06-15" in path:
                raise NatStatError("CONNECTION_REPLACED")
            return super().get(path)

    with pytest.raises(NatStatError):
        run([DAY, date(2026, 6, 15)], Fails(answers()), files)
    assert StatSeason.objects.count() == 2


def test_a_full_database_stops_the_run_and_keeps_the_file(rosters, files, database):
    database.size = 780_000_000
    with pytest.raises(Refused, match="has 780 MB"):
        run([DAY], FakeInterstat(answers()), files)
    assert (len(files), StatLine.objects.count(), StatSeason.objects.count()) == (1, 0, 0)

    database.size = 500_000_000
    assert "1 games, 2 lines. 2 added" in next(update_stats.rebuild(None, NoClient(), files))


def test_the_playoffs_are_asked_for_once_a_season(rosters, files):
    found = answers() | {
        "game/mlb/2026-10-01,500": {"games": {"a": game("2", performance(), day="2026-10-01")}},
        "bracket/mlb/2026": {"bracket": {"a": {"games": [{"id": "2"}]}}},
    }
    interstat = FakeInterstat(found)

    run([DAY, date(2026, 10, 1)], interstat, files)

    assert interstat.asked.count("bracket/mlb/2026") == 1
    assert list(StatLine.objects.filter(postseason=True).values_list("game_id", flat=True)) == ["2"]


def test_a_player_without_an_mlb_id_is_saved_once_natstat_has_one(rosters, files):
    row = {"id": "99", "name": "Late Arrival", "code": ""}
    client = SimpleNamespace(rows=lambda endpoint, *asked: [] if endpoint == "pitchfx" else [{"id": "1"}, row])
    found = {MLB: {"games": {"a": game("1", performance(), performance("99"))}}}

    said = run([DAY], FakeInterstat(found), files, client)
    assert said[1] == "  Not saved: Player 99 (99) has no MLB ID"
    assert StatLine.objects.count() == 1

    row["code"] = "999"
    assert len(list(update_stats.rebuild(None, client, files))) == 2
    assert StatLine.objects.count() == 2
    assert Person.objects.filter(display_name="Late Arrival").exists()
    assert list(update_stats.rebuild(None, client, files)) == [SIZES]


def test_a_team_on_two_levels_is_named(rosters, files):
    found = {MINORS: {"games": {"a": game("1", performance(), league="CAR"), "b": game("2", performance(), league="SAL")}}}
    assert "Club milb has games on two levels in 2026" in run([DAY], FakeInterstat(found), files)[-2]


# --- commands --------------------------------------------------------------------------


@pytest.fixture
def asked(monkeypatch, settings):
    """What the commands ask for, without asking NatStat or R2."""
    settings.NATSTAT_KEY = settings.NATSTAT_INTERSTAT_SECRET = "a-secret"
    calls = []
    monkeypatch.setattr(update_stats, "raw_store", lambda: None)
    monkeypatch.setattr(update_stats, "update", lambda days, *rest: calls.append(days) or ["one line"])
    monkeypatch.setattr(update_stats, "rebuild", lambda days, *rest: calls.append(days) or [])
    monkeypatch.setattr(update_stats, "load_pitches", lambda days, *rest: calls.append(days) or [])
    return calls


def test_the_nightly_run_takes_today_and_yesterday(asked, capsys):
    call_command("update_stats")
    [[yesterday, today]] = asked
    assert (today - yesterday).days == 1
    assert "one line\nStats are up to date" in capsys.readouterr().out


def test_other_days_can_be_named(asked):
    call_command("update_stats", since=date(2026, 6, 1), until=date(2026, 6, 30))
    call_command("rebuild_stats", "2026-06-14")
    call_command("rebuild_stats")
    call_command("load_pitches", "2026-06-14")
    call_command("load_pitches", "2026-06-14", "2026-06-20")
    assert (len(asked[0]), asked[1], asked[2]) == (30, {DAY}, None)
    assert (asked[3], len(asked[4])) == ({DAY}, 7)


def test_pitches_need_days_in_order(asked):
    with pytest.raises(CommandError, match="The first day"):
        call_command("load_pitches", "2026-06-14", "2026-06-13")
    assert asked == []


@pytest.mark.parametrize("days", [{"since": date(2026, 6, 2), "until": date(2026, 6, 1)}, {"until": date(2999, 1, 1)}])
def test_days_that_make_no_sense_are_refused(asked, days):
    with pytest.raises(CommandError, match="The first day"):
        call_command("update_stats", **days)
    assert asked == []


@pytest.mark.parametrize("error", [NatStatError, Refused])
def test_a_command_says_what_went_wrong(asked, monkeypatch, error):
    def fails(*rest):
        raise error("CONNECTION_REPLACED")

    monkeypatch.setattr(update_stats, "update", fails)
    with pytest.raises(CommandError, match="CONNECTION_REPLACED"):
        call_command("update_stats")
