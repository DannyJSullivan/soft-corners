"""Finding a player by name, through the public address. All made up."""

from datetime import date

import pytest

from people.models import Person, PersonAlias, Team
from stats.models import StatSeason

pytestmark = pytest.mark.django_db


@pytest.fixture
def people(db):
    """By how long they played, none of them with a card."""

    def people(*names):
        return [
            Person.objects.create(display_name=name, first_year=2000, last_year=2020 - place)
            for place, name in enumerate(names)
        ]

    return people


@pytest.fixture
def search(client):
    def search(q, **more):
        response = client.get("/api/players", {"q": q, **more})
        assert response.status_code == 200, response.content
        return response.json()

    return search


def names(found):
    return [player["name"] for player in found["players"]]


def test_cards_come_first_and_then_the_longest_career(search, people, versions):
    people("Ben Long", "Ben Shorter")
    Person.objects.create(display_name="Ben Unknown")

    found = search("ben")

    assert names(found) == ["Ben Sampler", "Ben Long", "Ben Shorter", "Ben Unknown"]
    assert [player["cards"] for player in found["players"]] == [2, 0, 0, 0]
    assert (found["count"], found["page_count"], found["nearest"]) == (4, 1, False)


@pytest.mark.parametrize(
    "q, found",
    [
        ("example", ["José Example"]),
        ("exam jos", ["José Example"]),  # each word starts a word, in any order
        ("JOSÉ", ["José Example"]),
        ("oneil", ["Tip O'Neil"]),
        ("o'neil", ["Tip O'Neil"]),
        ("kebryan", ["Ke'Bryan Sample"]),
        ("jd", ["J.D. Tester", "J. D. Spaced"]),
        ("J.D. Tester", ["J.D. Tester"]),
        ("crow-arm", ["Pete Crow-Armstrong"]),
        ("armstrong", ["Pete Crow-Armstrong"]),
        ("(", []),
        ("", []),
        (" - ", []),
    ],
)
def test_what_a_name_finds(search, people, q, found):
    people("José Example", "Tip O'Neil", "Ke'Bryan Sample", "J.D. Tester", "J. D. Spaced", "Pete Crow-Armstrong")

    assert names(search(q)) == found


def test_the_middle_of_a_word_is_not_a_name(search, people):
    people("Al Strong", "Al Armstrong")

    assert names(search("strong")) == ["Al Strong"]


def test_another_spelling_finds_the_same_person(search, person):
    PersonAlias.objects.create(person=person, alias="Joey Sample")

    assert names(search("joey")) == names(search("sample")) == ["José Example"]


def test_a_misspelled_name_finds_those_that_look_like_it(search, people):
    people("Shohei Ohtani", "Paul Skenes", "Ada Sample")

    found = search("otani")

    assert names(found) == ["Shohei Ohtani"]
    assert (found["count"], found["page_count"], found["nearest"]) == (1, 1, True)
    assert names(search("skeens")) == ["Paul Skenes"]
    assert search("xqzwv") == {"players": [], "count": 0, "page_count": 0, "nearest": True}


def test_someone_merged_into_another_person_is_not_found(search, person):
    Person.objects.create(display_name="Jose Example", merged_into=person)

    assert [player["id"] for player in search("example")["players"]] == [person.pk]
    assert [player["id"] for player in search("exampel")["players"]] == [person.pk]


def test_what_it_says_about_someone(search, person, team):
    Person.objects.filter(pk=person.pk).update(birth_date=date(2000, 1, 2), first_year=2019, last_year=2026)
    minors = Team.objects.create(franchise=team.franchise, name="Aces", first_year=2000)
    for season, level, club in ((2025, "MLB", minors), (2026, "AAA", minors), (2026, "MLB", team), (2026, "A", None)):
        for role in ("batting", "pitching"):
            StatSeason.objects.create(
                person=person, source="natstat", season=season, level=level, team=club, role=role, games=1, stats={}
            )

    assert search("example")["players"] == [
        {
            "id": person.pk, "name": "José Example", "birth_date": "2000-01-02", "first_year": 2019, "last_year": 2026,
            "last_season": 2026, "teams": ["Test Club", "Aces"], "cards": 0,
        }
    ]  # fmt: skip


def test_pages(search, people, monkeypatch):
    monkeypatch.setattr("stats.queries.PAGE_SIZE", 2)
    people("Al One", "Al Two", "Al Three")

    first, second, third = (search("al", page=page) for page in (1, 2, 3))

    assert [names(first), names(second), names(third)] == [["Al One", "Al Two"], ["Al Three"], []]
    assert (first["count"], first["page_count"]) == (third["count"], third["page_count"]) == (3, 2)


@pytest.mark.parametrize(
    "q, most, shown",
    [("example", 3, 25), ("exampel", 6, 10)],  # two of the six begin and end a transaction
)
def test_the_number_of_queries_does_not_grow_with_the_people(
    client, people, django_assert_max_num_queries, q, most, shown
):
    people(*(f"Example {letter}" for letter in "abcdefghijklmnopqrstuvwxyz"))

    with django_assert_max_num_queries(most):
        found = client.get("/api/players", {"q": q}).json()

    assert len(found["players"]) == shown


def test_vercel_may_keep_it_even_for_someone_signed_in(client, user):
    client.force_login(user)

    response = client.get("/api/players", {"q": "example"})

    assert response["Cache-Control"] == "public, max-age=0, s-maxage=3600"
    assert not response.cookies


@pytest.mark.parametrize("query", ["", "?q=a&page=0", "?q=a&page=x", f"?q={'a' * 61}"])
def test_a_wrong_address_is_refused_and_not_kept(client, query):
    response = client.get(f"/api/players{query}")

    assert response.status_code == 422
    assert response["Cache-Control"] == "private, no-store"
