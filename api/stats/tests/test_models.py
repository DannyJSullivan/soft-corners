import datetime
from decimal import Decimal

from conftest import refused_by
from stats.models import PlayerSignal, StatLine, StatRole, StatSeason

GAME = {
    "source": "natstat:mlb",
    "game_id": "1",
    "played_on": datetime.date(2026, 6, 14),
    "level": "MLB",
    "stats": {},
}


def test_a_player_has_one_line_per_game_and_role(person):
    StatLine.objects.create(person=person, role=StatRole.BATTING, **GAME)
    StatLine.objects.create(person=person, role=StatRole.PITCHING, **GAME)

    with refused_by("stat_line_key"):
        StatLine.objects.create(person=person, role=StatRole.BATTING, **GAME)
    with refused_by("stat_line_role_check"):
        StatLine.objects.create(person=person, role="fielding", **GAME)


def test_a_season_is_stored_once_even_without_a_team(person):
    season = {"source": "natstat", "season": 2026, "level": "MLB", "role": "batting", "games": 1, "stats": {}}
    StatSeason.objects.create(person=person, **season)

    with refused_by("stat_season_key"):
        StatSeason.objects.create(person=person, **season)


def test_the_database_works_out_the_signal(person):
    signal = PlayerSignal.objects.create(
        person=person,
        as_of=GAME["played_on"],
        model_version="1",
        form_score=Decimal("1.5"),
        price_score=Decimal("0.25"),
        inputs={},
    )

    assert signal.signal == Decimal("1.25")
