from dataclasses import replace
from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from people.models import (
    Category,
    Franchise,
    FranchiseExternalId,
    Person,
    PersonAlias,
    PersonExternalId,
    PersonTeamSeason,
    Team,
)
from people.ports import Club, ClubName, NamedYears, RegisterPerson, Roster, RosterPlayer
from people.services import add_club_names, load_clubs, load_register, load_rosters
from shared.errors import Refused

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


def ids_of(person):
    return dict(person.personexternalid_set.values_list("source", "external_id"))


def test_someone_without_an_mlb_id_is_found_by_their_retrosheet_id():
    gibson = RegisterPerson(None, "Josh Gibson", None, 1930, 1946, "gibsj101")
    namesake = RegisterPerson(None, "Josh Gibson", None, 1950, 1951, "gibsj102")

    assert load_register([gibson, namesake]).people_added == 2
    before = everything()
    assert load_register([gibson, namesake]).people_added == 0
    assert everything() == before
    assert load_register([replace(gibson, birth_date=date(1911, 12, 21))]).people_updated == 1


def test_an_mlb_id_that_the_register_adds_later_joins_the_same_person():
    load_register([RegisterPerson(None, "Josh Gibson", retrosheet_id="gibsj101")])
    person = Person.objects.get()

    for _ in range(2):
        report = load_register([RegisterPerson("999", "Joshua Gibson", retrosheet_id="gibsj101")])
        assert report.people_added == 0
    assert ids_of(Person.objects.get()) == {"mlbam": "999", "retro": "gibsj101"}

    # When the register loses it again, they are still the same person.
    assert load_register([RegisterPerson(None, "Josh Gibson", retrosheet_id="gibsj101")]).people_added == 0
    assert Person.objects.get() == person


def test_two_mlb_ids_are_two_people_even_with_one_retrosheet_id():
    load_register([RegisterPerson("1", "First", retrosheet_id="playt101")])
    load_register([RegisterPerson("1", "First"), RegisterPerson("2", "Second", retrosheet_id="playt101")])

    assert {person.display_name: ids_of(person) for person in Person.objects.all()} == {
        "First": {"mlbam": "1", "retro": "playt101"},
        "Second": {"mlbam": "2"},
    }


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


EXPOS = Club(
    {"natstat:mlb": ("72",), "retro": ("MON", "WAS")},
    (NamedYears("Montreal Expos", 1969, 2004), NamedYears("Washington Nationals", 2005)),
)
GRAYS = Club({"retro": ("HOM",)}, (NamedYears("Homestead Grays", 1925, 1948),))


def club_ids():
    return set(FranchiseExternalId.objects.values_list("source", "external_id", "franchise__name"))


def test_clubs_are_added_once_with_all_their_names_and_ids():
    teams = load_clubs("baseball", [EXPOS, GRAYS])
    before = everything()

    assert load_clubs("baseball", [EXPOS, GRAYS]) == teams
    assert everything() == before
    assert names_and_years() == {
        ("Montreal Expos", 1969, 2004),
        ("Washington Nationals", 2005, None),
        ("Homestead Grays", 1925, 1948),
    }
    assert club_ids() == {
        ("natstat:mlb", "72", "Washington Nationals"),
        ("retro", "MON", "Washington Nationals"),
        ("retro", "WAS", "Washington Nationals"),
        ("retro", "HOM", "Homestead Grays"),
    }
    # Rosters find the club that was added first.
    load(roster(RosterPlayer("11", "1", "Player"), team_id="72", name="Washington Nationals"))
    assert Franchise.objects.count() == 2


def test_a_club_we_have_keeps_its_teams_as_they_are():
    load(roster(RosterPlayer("11", "1", "Player"), team_id="72", name="Washington Nationals"))
    today = Team.objects.get()
    old = add_club_names({"Montréal Expos": ClubName(today.pk, 1970, 2003)})

    teams = load_clubs("baseball", [EXPOS])

    assert teams == {"Montreal Expos": old["Montréal Expos"], "Washington Nationals": today.pk}
    assert names_and_years() == {("Montréal Expos", 1970, 2003), ("Washington Nationals", 2024, None)}
    assert len(club_ids()) == 3


def test_a_name_that_came_back_is_one_team():
    names = (NamedYears("Reds", 1890, 1953), NamedYears("Redlegs", 1954, 1959), NamedYears("Reds", 1960))

    assert len(load_clubs("baseball", [Club({"retro": ("CIN",)}, names)])) == 2
    assert names_and_years() == {("Reds", 1890, None), ("Redlegs", 1954, 1959)}


def test_a_club_that_an_admin_added_is_used_unless_a_source_has_it():
    baseball = Category.objects.get(code="baseball")
    added = Franchise.objects.create(category=baseball, name="Homestead Grays")
    team = Team.objects.create(franchise=added, name="Homestead Grays", first_year=2024)
    load(roster(RosterPlayer("11", "1", "Player"), team_id="9", name="Stars"), source="natstat:milb")
    stars = Club({"retro": ("DT2",)}, (NamedYears("Stars", 1936, 1936), NamedYears("Detroit Stars", 1937, 1937)))

    teams = load_clubs("baseball", [GRAYS, stars])

    assert teams["Homestead Grays"] == team.pk
    assert Team.objects.filter(name="Stars").count() == 2


def test_a_club_that_is_two_in_the_database_is_refused():
    load_clubs("baseball", [replace(EXPOS, ids={"retro": ("MON",)}), replace(GRAYS, ids={"retro": ("WAS",)})])

    with pytest.raises(Refused, match="Washington Nationals is more than one club"):
        load_clubs("baseball", [EXPOS])


def test_more_clubs_do_not_mean_more_queries():
    def queries(count):
        clubs = [
            Club({"retro": (f"{count}-{n}",)}, (NamedYears(f"Club {n} of {count}", 1901),)) for n in range(count)
        ]
        with CaptureQueriesContext(connection) as captured:
            load_clubs("baseball", clubs)
        return len(captured)

    assert queries(1) == queries(50)
