"""The public page of a player, through its address. All made up."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from people.models import Franchise, Person, Team
from stats.models import StatLine, StatSeason

pytestmark = pytest.mark.django_db
TODAY = date(2026, 10, 20)  # far enough into the year for every game below, because a page starts at January 1


@pytest.fixture(autouse=True)
def today(monkeypatch):
    now = datetime(TODAY.year, TODAY.month, TODAY.day, tzinfo=UTC)
    monkeypatch.setattr("stats.queries.timezone", SimpleNamespace(now=lambda: now))


@pytest.fixture
def second(team):
    club = Franchise.objects.create(category=team.franchise.category, name="Second Club")
    return Team.objects.create(franchise=club, name="Second Club", first_year=2000)


@pytest.fixture
def season(person, team):
    def season(year=2026, level="MLB", role="batting", games=1, team=team, source="retrosheet", **stats):
        about = {"season": year, "level": level, "role": role, "games": games, "team": team}
        StatSeason.objects.create(person=person, source=source, stats=stats, **about)

    return season


@pytest.fixture
def game(person, team):
    def game(days_ago, level="MLB", role="batting", postseason=False, swings=None, number=1, **stats):
        StatLine.objects.create(
            person=person, source="natstat:mlb", game_id=f"{days_ago}{level}{number}", role=role, level=level, team=team,
            played_on=TODAY - timedelta(days=days_ago), postseason=postseason, stats=stats, swings=swings,
        )  # fmt: skip

    return game


@pytest.fixture
def page(client, person):
    def page():
        response = client.get(f"/api/players/{person.pk}")
        assert response.status_code == 200, response.content
        return response.json()

    return page


def column(table, name):
    """One column of a table, by the name of each row."""
    place = [column["name"] for column in table["columns"]].index(name)
    return [(row["name"], row["values"][place]) for row in table["rows"]]


def test_someone_without_stats_has_a_page(page, person):
    assert page() == {
        "id": person.pk, "name": "José Example", "birth_date": None, "last_season": None, "teams": [], "roles": []
    }  # fmt: skip


def test_recent_days_count_back_from_the_last_game(page, season, game):
    season(AB=500, H=150)
    for days_ago in (100, 106, 107, 114, 115, 129, 130):
        game(days_ago, AB=4, H=1)
    game(90, postseason=True, AB=4, H=4)

    [batting] = page()["roles"]

    assert batting["last_game"] == str(TODAY - timedelta(days=100))
    assert column(batting["main"], "G") == [
        ("Last 7 days", "2"), ("Last 15 days", "4"), ("Last 30 days", "6"), ("2026 season", "1"), ("MLB career", "1")
    ]  # fmt: skip


@pytest.mark.parametrize("days_ago, shown", [(240, True), (241, False)])
def test_recent_days_disappear_when_they_are_old(page, season, game, days_ago, shown):
    season(AB=500, H=150)
    game(days_ago, AB=4, H=1)

    [batting] = page()["roles"]

    assert (batting["last_game"] is not None) == shown
    assert [name for name, _ in column(batting["advanced"], "ISO")] == [
        *(["Last 30 days"] if shown else []), "2026 season", "MLB career"
    ]  # fmt: skip


def test_two_levels_have_a_row_each_and_the_career_is_mlb_only(page, season, game):
    season(2025, "AA", source="natstat", AB=100, H=50)
    season(2026, "AAA", source="natstat", AB=100, H=40)
    season(2026, "MLB", AB=100, H=20)
    game(10, AB=4, H=1)
    game(15, level="AAA", AB=4, H=2)

    [batting] = page()["roles"]

    assert column(batting["main"], "AVG") == [
        ("Last 7 days, MLB", ".250"), ("Last 7 days, AAA", ".500"),
        ("Last 15 days, MLB", ".250"), ("Last 15 days, AAA", ".500"),
        ("Last 30 days, MLB", ".250"), ("Last 30 days, AAA", ".500"),
        ("2026 season, MLB", ".200"), ("2026 season, AAA", ".400"), ("MLB career", ".200"),
    ]  # fmt: skip
    assert [(row["name"], row["level"]) for row in batting["seasons"]["rows"]] == [
        ("2026", "MLB"), ("2026", "AAA"), ("2025", "AA")
    ]  # fmt: skip


def test_a_minor_leaguer_has_no_career_and_always_sees_the_level(page, season):
    season(level="AA", source="natstat", AB=10, H=3)

    [batting] = page()["roles"]

    assert column(batting["main"], "AVG") == [("2026 season, AA", ".300")]


def test_a_traded_player_has_a_total_first(page, season, second):
    season(AB=420, H=136, games=105)
    season(AB=176, H=49, games=46, team=second)
    season(2025, AB=10, H=1)

    found = page()

    rows = found["roles"][0]["seasons"]["rows"]
    assert [(row["name"], row["team"], row["part"], row["values"][0], row["values"][2]) for row in rows] == [
        ("2026", "2 teams", False, "151", ".310"),
        ("2026", "Second Club", True, "46", ".278"),
        ("2026", "Test Club", True, "105", ".324"),
        ("2025", "Test Club", False, "1", ".100"),
    ]
    assert (found["last_season"], found["teams"]) == (2026, ["Second Club", "Test Club"])


def test_the_role_with_more_comes_first(page, season):
    season(role="batting", AB=3, SO=3)
    season(role="pitching", BF=700, OUTS=500)
    assert [role["role"] for role in page()["roles"]] == ["pitching", "batting"]

    season(2025, role="batting", AB=700)
    assert [role["role"] for role in page()["roles"]] == ["batting", "pitching"]


def test_a_pitcher_who_never_batted_is_only_a_pitcher(page, season):
    season(role="batting", games=30)
    season(role="pitching", games=30, BF=700)

    assert [role["role"] for role in page()["roles"]] == ["pitching"]


def test_a_game_without_a_plate_appearance_is_still_a_career(page, season):
    season(1905, games=1)

    [batting] = page()["roles"]

    assert column(batting["main"], "G") == [("1905 season", "1"), ("MLB career", "1")]
    assert column(batting["main"], "AVG") == [("1905 season", None), ("MLB career", None)]


def test_one_season_with_a_gap_leaves_a_dash_for_the_career(page, season):
    season(1904, role="pitching", OUTS=300, ER=20)
    season(1905, role="pitching", OUTS=300, ER=20, partial=["ER"])
    season(1906, role="pitching", OUTS=300, ER=20)

    [pitching] = page()["roles"]

    assert column(pitching["seasons"], "ERA") == [("1906", "1.80"), ("1905", None), ("1904", "1.80")]
    assert column(pitching["main"], "ERA") == [("1906 season", "1.80"), ("MLB career", None)]
    assert (pitching["main"]["gaps"], pitching["advanced"]["gaps"]) == (True, False)


def test_sacrifice_flies_are_moved_season_by_season(page, season):
    season(1953, AB=10, BB=10, SF=10)
    season(1954, AB=10, BB=10, SF=10)

    [batting] = page()["roles"]

    assert column(batting["main"], "OBP") == [("1954 season", ".333"), ("MLB career", ".400")]
    assert column(batting["main"], "PA") == [("1954 season", "30"), ("MLB career", "60")]


def test_swings_only_where_they_were_counted(page, season, game):
    season(2025, AB=1)
    assert page()["roles"][0]["swings"] is None

    season(2026, AB=1)
    season(2026, source="natstat", AB=1, ZP=10, ZS=7, OP=10, OS=2)
    game(3, AB=1, swings={"ZP": 1, "ZS": 1, "OP": 4, "OS": 1})
    game(4, AB=1)  # nobody counted its pitches

    [batting] = page()["roles"]

    assert column(batting["swings"], "O-Swing") == [
        ("Last 30 days", "25.0%"), ("2026 season", "20.0%"), ("Typical MLB hitter", "30.1%")
    ]  # fmt: skip


def chart(page):
    """The level, the number of the season, and how many days ago each point is."""
    found = page()["roles"][0]["chart"]
    if not found:
        return None
    days = [((TODAY - date.fromisoformat(point["day"])).days, point["value"]) for point in found["points"]]
    return found["level"], found["season_value"], days


def test_the_chart_starts_30_days_after_the_first_game(page, season, game):
    season(role="pitching", games=5, OUTS=135, ER=16, BF=1)
    game(60, role="pitching", OUTS=27, ER=9)
    game(31, role="pitching", OUTS=27)
    game(30, role="pitching", OUTS=27, ER=3)
    game(20, role="pitching", OUTS=18, ER=2)
    game(20, role="pitching", number=2, OUTS=9, ER=4)
    game(10, role="pitching", postseason=True, OUTS=27, ER=20)

    assert chart(page) == ("MLB", "3.20", [(30, "1.50"), (20, "3.00")])
    [pitching] = page()["roles"]
    assert (pitching["chart"]["stat"], pitching["chart"]["days"], pitching["chart"]["season"]) == ("ERA", 30, 2026)
    assert column(pitching["main"], "ERA")[2] == ("Last 30 days", "3.00")  # what the chart ends with


def test_one_point_is_not_a_chart(page, season, game):
    season(AB=1)
    game(50, AB=4, H=1)
    game(21, AB=4, H=1)
    game(20, AB=4, H=1)
    assert chart(page) is None

    game(19, AB=4, H=3)
    assert chart(page) == ("MLB", ".000", [(20, ".500"), (19, ".834")])


def test_a_day_without_a_number_is_left_out_of_the_chart(page, season, game):
    season(AB=1)
    game(100, AB=4, H=1)
    game(60)  # came in to run
    game(20, AB=4, H=1)
    game(19, AB=4, H=1)

    assert [days_ago for days_ago, _ in chart(page)[2]] == [20, 19]


def test_the_chart_has_one_level(page, season, game):
    season(level="AAA", source="natstat", AB=10, H=1)
    season(level="MLB", AB=10, H=2)
    for days_ago in (90, 50, 48):
        game(days_ago, level="AAA", AB=4, H=1)
    game(47, AB=4, H=2)
    assert chart(page)[0] == "AAA"

    game(16, AB=4, H=2)
    game(15, AB=4, H=2)
    assert chart(page) == ("MLB", ".400", [(16, "1.000"), (15, "1.000")])


@pytest.mark.parametrize("days_ago, plays", [(240, True), (241, False)])
def test_only_someone_who_plays_has_a_chart_and_a_milestone(page, season, game, days_ago, plays):
    season(2025, AB=100, HR=50)
    season(AB=100, HR=7)
    season(level="AAA", source="natstat", AB=100, HR=30)  # not part of the career
    for day in (days_ago, days_ago + 1, days_ago + 40):
        game(day, AB=4, H=1)

    [batting] = page()["roles"]

    assert (batting["chart"] is not None) == plays
    assert batting["milestone"] == (
        {"name": "home runs", "count": "57", "goal": "100", "left": "43"} if plays else None
    )


def test_a_minor_leaguer_has_no_milestone(page, season, game):
    season(level="AA", source="natstat", AB=100, HR=30)
    game(3, level="AA", AB=4, H=1)

    assert page()["roles"][0]["milestone"] is None


def test_a_long_career_takes_three_queries(client, person, season, game, django_assert_num_queries):
    for year in range(2000, 2027):
        season(year, AB=1)
        season(year, role="pitching", BF=1)
    for days_ago in range(1, 40):
        game(days_ago, AB=1)

    with django_assert_num_queries(3):
        client.get(f"/api/players/{person.pk}")


def test_vercel_may_keep_it_even_for_someone_signed_in(client, user, person):
    client.force_login(user)

    response = client.get(f"/api/players/{person.pk}")

    assert response["Cache-Control"] == "public, max-age=0, s-maxage=3600"
    assert not response.cookies


@pytest.mark.parametrize("number", [0, 99999999, 10**30])
def test_nobody(client, number):
    response = client.get(f"/api/players/{number}")

    assert response.status_code == 404
    assert response["Cache-Control"] == "private, no-store"


def test_someone_merged_into_another_person_has_no_page(client, person):
    old = Person.objects.create(display_name="Jose Example", merged_into=person)

    assert client.get(f"/api/players/{old.pk}").status_code == 404
