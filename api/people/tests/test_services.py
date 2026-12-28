from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from people.models import (
    Franchise,
    Person,
    PersonAlias,
    PersonExternalId,
    PersonTeamSeason,
    Team,
)
from people.ports import ClubName, RegisterPerson, Roster, RosterPlayer
from people.services import add_club_names, load_register, load_rosters

pytestmark = pytest.mark.django_db

REGISTER = [
    RegisterPerson("571970", "Max Muncy", date(1990, 8, 25), 2012, 2026, "muncm001"),
    RegisterPerson("691777", "Max Muncy", date(2002, 8, 25), 2021, 2026, "muncm002"),
    RegisterPerson("115136", "Ken Griffey Sr.", date(1950, 4, 10), 1969, 1991, "grifk001"),
    RegisterPerson("115135", "Ken Griffey Jr.", date(1969, 11, 21), 1987, 2010, "grifk002"),
]
ROSTERS = [
    Roster("1", "Los Angeles Dodgers", "Los Angeles Dodgers", 2025, (RosterPlayer("11", "571970", "Max Muncy"),)),
    Roster("2", "Athletics", "Athletics", 2025, (RosterPlayer("12", "691777", "Max Muncy"),)),
    Roster(
        "3",
        "Seattle Mariners",
        "Seattle Mariners",
        1990,
        (RosterPlayer("13", "115136", "Ken Griffey"), RosterPlayer("14", "115135", "Ken Griffey")),
    ),
]


def load(*rosters, source="natstat:mlb"):
    return load_rosters("baseball", source, rosters)


def roster(*players, team_id="1", name="Test Club", today=None, season=2024):
    return Roster(team_id, name, today or name, season, players)


def everything():
    models = (Person, PersonExternalId, PersonAlias, Franchise, Team, PersonTeamSeason)
    return [list(model.objects.order_by("pk").values()) for model in models]


def teams_of(mlb_id):
    person = Person.objects.get(personexternalid__source="mlbam", personexternalid__external_id=mlb_id)
    return list(person.personteamseason_set.order_by("season").values_list("team__name", "season"))


def test_people_who_share_a_name_stay_apart():
    load_register(REGISTER)
    load(*ROSTERS)

    assert teams_of("571970") == [("Los Angeles Dodgers", 2025)]
    assert teams_of("691777") == [("Athletics", 2025)]
    assert Person.objects.filter(display_name="Max Muncy").count() == 2
    # On one team in one season, under one name, and still two people.
    assert teams_of("115136") == teams_of("115135") == [("Seattle Mariners", 1990)]
    assert set(PersonAlias.objects.values_list("person__display_name", "alias")) == {
        ("Ken Griffey Sr.", "Ken Griffey"),
        ("Ken Griffey Jr.", "Ken Griffey"),
    }


def test_loading_twice_adds_nothing():
    load_register(REGISTER)
    load(*ROSTERS)
    before = everything()

    register = load_register(REGISTER)
    report = load(*ROSTERS)

    assert everything() == before
    assert (register.people_added, register.people_updated) == (0, 0)
    assert (report.people_added, report.teams_added, report.roster_rows_added) == (0, 0, 0)
    assert not report.id_conflicts


def test_the_register_updates_years_but_not_names():
    load_register([RegisterPerson("1", "A. Player", last_year=2025)])
    Person.objects.update(display_name="A Better Name")

    report = load_register([RegisterPerson("1", "A. Player", date(2000, 1, 2), 2020, 2026)])

    person = Person.objects.get()
    assert report.people_updated == 1
    assert (person.display_name, person.birth_date, person.first_year, person.last_year) == (
        "A Better Name",
        date(2000, 1, 2),
        2020,
        2026,
    )


def test_a_gap_in_the_register_does_not_erase_a_birth_date():
    load_register(REGISTER[:1])
    load_register([RegisterPerson("571970", "Max Muncy")])

    assert Person.objects.get().birth_date == date(1990, 8, 25)


def test_a_player_the_register_does_not_have_yet_is_added():
    report = load(roster(RosterPlayer("11", "999", "New Player", date(2006, 5, 1))))

    assert report.people_added == 1
    assert Person.objects.get().birth_date == date(2006, 5, 1)
    assert teams_of("999") == [("Test Club", 2024)]


def test_a_player_without_an_mlb_id_is_reported_and_never_linked_by_name():
    load_register(REGISTER)

    report = load(roster(RosterPlayer("11", None, "Max Muncy")))

    assert report.without_mlb_id == ["Max Muncy (11)"]
    assert not PersonTeamSeason.objects.exists()


def test_an_id_that_disagrees_is_reported_and_left_alone():
    load(roster(RosterPlayer("11", "1", "First"), RosterPlayer("12", "2", "Second")))

    report = load(roster(RosterPlayer("11", "2", "Second"), RosterPlayer("13", "1", "First"), season=2025))

    assert report.id_conflicts == ["First (13)", "Second (11)"]
    saved = PersonExternalId.objects.filter(source="natstat:mlb")
    assert dict(saved.values_list("external_id", "person__display_name")) == {"11": "First", "12": "Second"}
    # The MLB ID still says who played.
    assert teams_of("2") == [("Test Club", 2024), ("Test Club", 2025)]


def test_one_player_in_mlb_and_the_minors_is_one_person():
    load(roster(RosterPlayer("11", "1", "Player")))
    load(roster(RosterPlayer("900", "1", "Player"), team_id="70", name="Farm Club"), source="natstat:milb")

    person = Person.objects.get()
    ids = dict(person.personexternalid_set.values_list("source", "external_id"))
    assert ids == {"mlbam": "1", "natstat:mlb": "11", "natstat:milb": "900"}


def test_a_player_traded_during_the_season_is_on_both_teams():
    player = RosterPlayer("11", "1", "Player")
    load(roster(player, team_id="1", name="First Club"), roster(player, team_id="2", name="Second Club"))

    assert sorted(teams_of("1")) == [("First Club", 2024), ("Second Club", 2024)]


@pytest.mark.parametrize("order", [(1990, 2004, 2024), (2024, 1990, 2004)])
def test_a_club_that_moved_is_one_franchise_with_two_names(order):
    names = {1990: "Montreal Expos", 2004: "Montreal Expos", 2024: "Washington Nationals"}
    for season in order:
        player = RosterPlayer(str(season), str(season), "Player")
        load(roster(player, name=names[season], today="Washington Nationals", season=season))

    assert Franchise.objects.get().name == "Washington Nationals"
    assert set(Team.objects.values_list("name", "first_year", "last_year")) == {
        ("Montreal Expos", 1990, 2004),
        ("Washington Nationals", 2024, None),
    }


def test_a_club_that_changes_its_name_ends_the_old_one():
    player = RosterPlayer("11", "1", "Player")
    load(roster(player, name="Old Name", season=2025))
    load(roster(player, name="New Name", season=2026))

    assert Franchise.objects.get().name == "New Name"
    assert set(Team.objects.values_list("name", "first_year", "last_year")) == {
        ("Old Name", 2025, 2025),
        ("New Name", 2026, None),
    }


def names_and_years():
    return set(Team.objects.values_list("name", "first_year", "last_year"))


def test_an_old_name_joins_its_club_and_its_years_can_be_corrected():
    load(roster(RosterPlayer("11", "1", "Player"), name="New Name"))
    club = Team.objects.get().pk

    first = add_club_names({"Óld Name": ClubName(club, 1932, 1956)})
    # Another name of the club leads to it just as well, and so does another spelling.
    again = add_club_names({"Old Name": ClubName(first["Óld Name"], 1932, 1957)})

    assert again["Old Name"] == first["Óld Name"]
    assert Franchise.objects.count() == 1
    assert names_and_years() == {("New Name", 2024, None), ("Óld Name", 1932, 1957)}


def test_the_years_of_a_team_with_rosters_are_left_alone():
    load(roster(RosterPlayer("11", "1", "Player"), name="Old Name", today="New Name"))

    add_club_names({"Old Name": ClubName(Team.objects.get().pk, 1932, 1957)})

    assert names_and_years() == {("Old Name", 2024, 2024)}


def test_a_new_name_keeps_the_year_it_was_first_seen():
    load(roster(RosterPlayer("11", "1", "Player"), name="Old Name"))
    club = Team.objects.get().pk

    for year in (2025, 2026):
        add_club_names({"New Name": ClubName(club, year)})

    assert names_and_years() == {("Old Name", 2024, None), ("New Name", 2025, None)}


def test_more_club_names_do_not_mean_more_queries():
    load(*[roster(RosterPlayer(str(n), str(n), "Player"), team_id=str(n), name=f"Club {n}") for n in range(20)])
    clubs = list(Team.objects.values_list("pk", flat=True))

    def queries(count):
        with CaptureQueriesContext(connection) as captured:
            add_club_names({f"Old {n} of {count}": ClubName(clubs[n], 1901, 1902) for n in range(count)})
        return len(captured)

    assert queries(1) == queries(20)


def test_a_team_without_players_is_not_saved():
    load(roster(name="Not Founded Yet"))

    assert not Franchise.objects.exists()


def test_more_players_do_not_mean_more_queries():
    def queries(first, count):
        players = [RosterPlayer(str(n), str(n), f"Player {n}") for n in range(first, first + count)]
        rosters = [
            roster(*players[n::5], team_id=str(first + n), name=f"Club {first + n}") for n in range(5)
        ]
        with CaptureQueriesContext(connection) as captured:
            load(*rosters)
        return len(captured)

    assert queries(1, 5) == queries(1000, 500)
