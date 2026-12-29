"""Finding cards, through the public addresses. All made up."""

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext

from catalog.models import CardSearch, Parallel, Release, ReleaseStatus
from catalog.ports import NewCard, NewParallel, NewPerson, NewRelease, NewSet
from catalog.services import add_release
from people.models import Franchise, Person, Team

pytestmark = pytest.mark.django_db


def parallels(*numbers):
    runs = {"Gold Foil": 50, "Gold Border": 2026, "Rose Gold Foil": 50, "Red Foil": 5, "Refractor": None}
    return tuple(NewParallel(name, run, frozenset(numbers)) for name, run in runs.items())


@pytest.fixture
def people(team):
    socks = Team.objects.create(
        franchise=Franchise.objects.create(category=team.franchise.category, name="Red Socks"),
        name="Red Socks",
        first_year=2000,
    )
    names = {"ada": "Ada Exámple", "ben": "Ben Black", "cy": "Cy Sampler"}
    people = {key: Person.objects.create(display_name=name) for key, name in names.items()}
    return {
        "ada": NewPerson(people["ada"].pk, "A.J. Exámple Jr.", team.pk),
        "ben": NewPerson(people["ben"].pk, "Ben Black", team.pk),
        "cy": NewPerson(people["cy"].pk, "Cy Sampler", socks.pk),
    }


@pytest.fixture
def series(people, team):
    """Two series of one brand. In Series 2, Ada's card is number 1."""

    def release(name, sets):
        return add_release(
            NewRelease(team.franchise.category_id, "Maker", "Brand", name, 2026, "2026", None, tuple(sets))
        )[0]

    ada, ben, cy = (people[key] for key in ("ada", "ben", "cy"))
    base = (
        NewCard("7", False, (), (ada, ben), title="Leaders"),
        NewCard("20", True, (), (ada,)),
        NewCard("30", False, (), (ben,)),
        NewCard("40", False, ("1st",), (cy,)),
        NewCard("50", False, (), (), title="Team Card", team_id=team.pk),
    )
    autographs = (NewCard("BA-1", False, (), (ada,)),)
    return (
        release(
            "2026 Brand Series 1",
            [
                NewSet("Autographs", "autograph", 99, parallels("BA-1"), autographs),
                NewSet("Base Set", "base", None, parallels("7", "20", "30", "40"), base),
            ],
        ),
        release("2026 Brand Series 2", [NewSet("Base Set", "base", None, (), (NewCard("1", False, (), (ada,)),))]),
    )


@pytest.fixture
def search(client, series):
    def search(q="", **filters):
        response = client.get("/api/catalog/search", {"q": q, **filters})
        assert response.status_code == 200, response.content
        return response.json()

    return search


def numbers(results):
    return [card["number"] for card in results["cards"]]


def versions(card):
    return [version["name"] for version in card["versions"]]


def test_a_color_and_a_print_run_fit_the_same_version(search):
    results = search("2026 brand example gold /50")

    # Each card is there once, and a player's plain base card comes first.
    assert numbers(results) == ["20", "7", "BA-1"]
    assert [versions(card) for card in results["cards"]] == [["Gold Foil"]] * 3
    assert [card["version_count"] for card in results["cards"]] == [6, 6, 6]
    assert (results["card_count"], results["version_count"]) == (3, 3)


def test_the_release_tells_two_series_apart(search):
    assert numbers(search("brand series 1 example")) == ["20", "7", "BA-1"]
    assert numbers(search("brand series 2 example")) == ["1"]
    assert {card["release_name"] for card in search("example")["cards"]} == {"2026 Brand Series 1", "2026 Brand Series 2"}


def test_a_misspelled_name_is_corrected(search):
    results = search("exmple series 2")

    assert numbers(results) == ["1"]
    assert results["corrected"] == {"exmple": "example"}


def test_a_word_that_is_on_a_card_is_not_corrected(search):
    assert search("example")["corrected"] == {}


@pytest.mark.parametrize("q", ["aj example", "A.J. EXÁMPLE", "ada example", "#20"])
def test_other_ways_to_write_it(search, q):
    assert "20" in numbers(search(q))


def test_a_color_can_be_part_of_a_name(search):
    red_socks = search("red socks")
    assert numbers(red_socks) == ["40"] and len(red_socks["cards"][0]["versions"]) == 6
    assert versions(search("red socks gold")["cards"][0]) == ["Gold Foil", "Gold Border"]
    # The player with that name comes before another card's black version.
    assert numbers(search("black"))[0] == "30"


@pytest.mark.parametrize(
    ("q", "found"),
    [
        ("example rookie", ["20"]),
        ("example auto", ["BA-1"]),
        ("1st", ["40"]),
        ("leaders", ["7"]),
        ("ba-1", ["BA-1"]),
        ("nobody", []),
        ("example relic", []),
        ("a\0b & | ' <-> ½", []),
    ],
)
def test_what_a_search_finds(search, q, found):
    assert numbers(search(q)) == found


def test_the_name_of_a_parallel_can_be_searched(search):
    assert versions(search("sampler refractor")["cards"][0]) == ["Refractor"]


def test_filters(search, series, people, team):
    first, second = series
    base = first.cardset_set.get(key="base-set")

    # Without a search, cards are in checklist order.
    assert numbers(search(set=base.pk)) == ["7", "20", "30", "40", "50"]
    assert numbers(search(release=second.pk)) == ["1"]
    assert numbers(search(team=team.pk, set=base.pk)) == ["7", "20", "30", "50"]
    assert numbers(search(kind="autograph")) == ["BA-1"]
    assert numbers(search(mark=["Rookie", "1st"])) == ["20", "40"]
    assert versions(search(color="Rose Gold")["cards"][0]) == ["Rose Gold Foil"]
    ada = search(player=people["ada"].person_id)
    assert (ada["player"], numbers(ada)) == ("Ada Exámple", ["20", "1", "7", "BA-1"])


def test_counts_beside_the_checkboxes(search):
    results = search("series 1 example", kind="base", print_run=["1", "26-99"])

    def counts(group):
        return {choice["value"]: choice["count"] for choice in results[group]}

    # Each group's counts ignore the boxes ticked in that group, and follow those in the other.
    assert counts("kinds") == {"base": 2, "autograph": 1}
    assert counts("print_runs") == {"1": 0, "2-25": 2, "26-99": 4, "100-up": 2, "none": 4}
    assert (results["card_count"], results["version_count"]) == (2, 4)


def test_pages(search, monkeypatch):
    monkeypatch.setattr("catalog.queries.PAGE_SIZE", 4)

    first, second, third = (search(page=page) for page in (1, 2, 3))

    assert (first["card_count"], first["page_count"]) == (7, 2)
    assert [len(page["cards"]) for page in (first, second, third)] == [4, 3, 0]
    assert not {c["id"] for c in first["cards"]} & {c["id"] for c in second["cards"]}


@pytest.mark.parametrize(
    ("filters", "most"),
    [({}, 6), ({"q": "example gold /50"}, 7), ({"q": "exmple braand"}, 11)],
)
def test_the_number_of_queries_does_not_grow_with_the_cards(search, people, filters, most):
    with CaptureQueriesContext(connection) as queries:
        found = search(**filters)

    assert len(found["cards"]) > 2
    assert len(queries) <= most


def test_only_published_cards_are_found(client, search, series):
    card = search("sampler")["cards"][0]["id"]
    CardSearch.objects.all().delete()
    Release.objects.update(status=ReleaseStatus.DRAFT)
    call_command("rebuild_search")

    assert search()["card_count"] == 0
    assert client.get(f"/api/catalog/cards/{card}").status_code == 404


def test_rebuild_search_brings_everything_back(search, capsys):
    before = search("example gold /50")
    CardSearch.objects.update(doc="old")
    Parallel.objects.update(color=None, finish=None)

    call_command("rebuild_search")

    assert capsys.readouterr().out.splitlines() == [
        "10 parallels changed color or finish", "2026 Brand Series 1: 6 cards", "2026 Brand Series 2: 1 cards"
    ]  # fmt: skip
    assert search("example gold /50") == before


def test_one_card(client, search, django_assert_max_num_queries):
    found = search("series 1 sampler")["cards"][0]

    with django_assert_max_num_queries(4):
        card = client.get(f"/api/catalog/cards/{found['id']}").json()

    assert card == found
    assert (card["name"], card["teams"], card["marks"]) == ("Cy Sampler", ["Red Socks"], ["1st"])
    assert [(v["name"], v["color"], v["print_run"]) for v in card["versions"]][:3] == [
        ("Base", None, None), ("Gold Foil", "Gold", 50), ("Gold Border", "Gold", 2026)
    ]  # fmt: skip
    assert search("team card")["cards"][0]["name"] == "Test Club"


def test_the_choices_in_the_filters(client, series, django_assert_max_num_queries):
    with django_assert_max_num_queries(5):
        options = client.get("/api/catalog/filters").json()

    assert [(r["name"], len(r["sets"])) for r in options["releases"]] == [
        ("2026 Brand Series 1", 2), ("2026 Brand Series 2", 1)
    ]  # fmt: skip
    assert [team["name"] for team in options["teams"]] == ["Red Socks", "Test Club"]
    assert (options["colors"], options["marks"]) == (["Gold", "Red", "Rose Gold"], ["Rookie", "1st"])


def test_the_grades_to_pick_from(client, db, django_assert_max_num_queries):
    with django_assert_max_num_queries(1):
        graders = client.get("/api/catalog/graders").json()

    assert [grader["code"] for grader in graders] == ["PSA", "BGS", "BVG", "SGC", "CGC", "TAG"]
    assert [grade["name"] for grade in graders[1]["grades"]][:3] == ["BGS 10 Black Label", "BGS 10 Pristine", "BGS 9.5"]
    assert sum(len(grader["grades"]) for grader in graders) == 124


@pytest.mark.parametrize("path", ["search?q=example", "filters", "graders", "cards/{}"])
def test_vercel_may_keep_an_answer_even_for_someone_signed_in(client, user, search, path):
    client.force_login(user)
    card = search("sampler")["cards"][0]["id"]

    response = client.get("/api/catalog/" + path.format(card))

    assert response["Cache-Control"] == "public, max-age=0, s-maxage=3600"
    assert not response.cookies


@pytest.mark.parametrize(
    "path", ["search?page=0", "search?kind=nope", "search?mark=nope", "search?print_run=7", "search?q=" + "a" * 201]
)
def test_a_wrong_address_is_refused_and_not_kept(client, path):
    response = client.get("/api/catalog/" + path)

    assert response.status_code == 422
    assert response["Cache-Control"] == "private, no-store"


@pytest.mark.parametrize("card", [0, 99999999, 10**30])
def test_a_card_that_does_not_exist(client, card):
    response = client.get(f"/api/catalog/cards/{card}")

    assert response.status_code == 404
    assert response["Cache-Control"] == "private, no-store"
