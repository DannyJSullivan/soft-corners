import pytest
from django.apps import apps
from django.db import connection
from django.test.utils import CaptureQueriesContext

from importing.models import BatchStatus, Decision, ImportBatch, ImportName
from importing.queries import WHY, WHY_WITHOUT_TEAM, NameCounts, links_to_check, name_counts, pending_names
from importing.services import ImportRefused, confirm_name, match_names, save_sheet
from people.models import Person, PersonAlias
from people.ports import RegisterPerson, Roster, RosterPlayer
from people.rules import Evidence
from people.services import load_register, load_rosters

pytestmark = pytest.mark.django_db

PEOPLE = {"1": "Ada Exámple", "2": "Ada Example", "3": "Ben Sample", "4": "Cy Tester"}  # by MLB ID


@pytest.fixture(autouse=True)
def rosters():
    load_register([RegisterPerson(mlb_id, name) for mlb_id, name in PEOPLE.items()])
    play("Springfield Owls", 2024, "1", "3")
    play("Rivertown Otters", 2025, "2", "4")


def play(team, season, *mlb_ids):
    players = tuple(RosterPlayer(f"n{i}", i, PEOPLE.get(i, "Ben Sample")) for i in mlb_ids)
    load_rosters("baseball", "natstat:milb", [Roster(team, team, team, season, players)])


def sheet(*names, release="2025 Example Baseball"):
    cards = [f"{number} {name}" for number, name in enumerate(names, 1)]
    return save_sheet("\n".join([f"release: {release}", "## Base Set | base", *cards]), "Example Site").pk


def matched(*names, **options):
    batch = sheet(*names, **options)
    match_names(batch)
    return batch


def person(mlb_id):
    return Person.objects.get(personexternalid__source="mlbam", personexternalid__external_id=mlb_id)


def only(batch):
    return ImportName.objects.get(batch=batch)


def test_links_what_is_certain_and_leaves_the_rest_pending():
    batch = matched(
        "Ada Example - Springfield Owls",
        "ADA EXAMPLE - Rivertown Otters",
        "Ben Sample - Rivertown Otters",
        "Ben Sample - ACL Owls",
        "Cy Tester Jr. - Rivertown Otters",
        "Nobody Known - Rivertown Otters",
        "Ben Sampel - Springfield Owls",
    )

    names = ImportName.objects.filter(batch=batch).order_by("pk")
    assert list(names.values_list("person", "decision")) == [
        (person("1").pk, Decision.AUTO),
        (person("2").pk, Decision.AUTO),
        *[(None, Decision.PENDING)] * 5,
    ]
    # The ones with a suggestion come last.
    ben = person("3").pk
    assert [(name.evidence, name.suggested_id) for name in pending_names(batch)] == [
        (Evidence.SUFFIX, None),
        (None, None),
        (Evidence.SIMILAR, None),
        (Evidence.OTHER_TEAM, ben),
        (Evidence.NO_ROSTER, ben),
    ]
    # A similar name is only a suggestion, so it still counts as not found.
    assert name_counts(batch) == NameCounts(linked=2, confirmed=0, review=3, not_found=2)
    assert ImportBatch.objects.get(pk=batch).status == BatchStatus.IN_REVIEW


def test_a_reason_ends_without_a_period():
    # The pages add one.
    assert not [why for why in [*WHY.values(), WHY_WITHOUT_TEAM] if why.endswith(".")]


def test_a_roster_from_another_year_proves_nothing():
    play("Springfield Owls", 2023, "4")
    play("Springfield Owls", 2026, "4")

    assert only(matched("Cy Tester - Springfield Owls")).decision == Decision.PENDING


def test_a_player_from_other_seasons_is_not_suggested():
    play("Springfield Owls", 2023, "1")  # Cy only has a roster from 2025

    (name,) = pending_names(matched("Cy Tester - ACL Owls", release="2025 Example Baseball"))
    assert name.suggested_id == person("4").pk
    (name,) = pending_names(matched("Cy Tester - ACL Owls", release="2024 Example Baseball"))
    assert name.suggested_id is None


def test_a_retired_player_is_suggested_when_the_card_shows_a_team():
    load_register(
        [
            RegisterPerson("20", "Old Timer", last_year=1956),
            RegisterPerson("21", "Common Name", last_year=1930),
            RegisterPerson("22", "Common Name", last_year=1990),
        ]
    )
    batch = matched("Old Timer - Rivertown Robins", "Old Timer - no team", "Common Name - Rivertown Robins")

    names = {(name.printed, name.suggested_id) for name in pending_names(batch)}
    assert names == {
        ("Old Timer - Rivertown Robins", person("20").pk),
        ("Old Timer - no team", None),
        ("Common Name - Rivertown Robins", None),
    }
    # It stays a suggestion.
    assert name_counts(batch).linked == 0
    assert {name.why for name in pending_names(batch) if not name.printed_team} == {WHY_WITHOUT_TEAM}


def test_a_name_without_a_team_is_asked_about_on_every_sheet():
    confirm_name(only(matched("Ben Sample - no team")).pk, person("3").pk)

    again = matched("Ben Sample - no team", release="2025 Example Update")

    assert only(again).decision == Decision.PENDING
    # An answer is still kept when its own sheet is matched again.
    confirm_name(only(again).pk, person("3").pk)
    match_names(again)
    assert only(again).decision == Decision.CONFIRMED


def test_matching_again_uses_new_rosters_and_keeps_your_decisions():
    batch = matched("Ben Sample - Rivertown Otters", "Cy Tester - Springfield Owls")
    ben, cy = pending_names(batch)
    confirm_name(ben.id, person("4").pk)

    play("Springfield Owls", 2025, "4")
    match_names(batch)

    assert ImportName.objects.get(pk=ben.id).person == person("4")
    assert ImportName.objects.get(pk=cy.id).decision == Decision.AUTO
    assert name_counts(batch) == NameCounts(linked=1, confirmed=1, review=0, not_found=0)


def test_a_confirmed_spelling_links_by_itself_on_the_right_team():
    first = matched("Cy Tester Jr. - Rivertown Otters")
    confirm_name(only(first).pk, person("4").pk)
    assert list(PersonAlias.objects.values_list("person", "alias")) == [(person("4").pk, "Cy Tester Jr.")]

    play("Lake-Side Larks", 2025, "4")
    assert only(matched("Cy Tester Jr. - Lake-Side Larks")).person == person("4")
    # The spelling alone is still not enough.
    assert only(matched("Cy Tester Jr. - Springfield Owls")).decision == Decision.PENDING


def test_a_confirmed_name_and_team_is_not_asked_about_again():
    first = matched("Ben Sample - ACL Owls")
    confirm_name(only(first).pk, person("3").pk)
    play("Rivertown Otters", 2030, "4")
    play("Rivertown Otters", 2031, "4")

    for release in ("2025 Example Update", "2031 Example Baseball"):
        again = only(matched("BEN SAMPLE - A.C.L. Owls", release=release))
        assert (again.person, again.decision) == (person("3"), Decision.AUTO)
    # Another team is another question.
    assert only(matched("Ben Sample - FCL Owls")).decision == Decision.PENDING


def test_it_asks_again_when_someone_new_with_the_name_joins_the_team():
    confirm_name(only(matched("Ben Sample - Rivertown Otters")).pk, person("3").pk)

    load_register([RegisterPerson("9", "Ben Sample")])
    play("Rivertown Otters", 2026, "9")

    assert only(matched("Ben Sample - Rivertown Otters", release="2026 Example")).decision == Decision.PENDING


def test_changing_an_answer_takes_the_spelling_with_it():
    name = only(matched("Cy Tester Jr. - Rivertown Otters"))

    confirm_name(name.pk, person("3").pk)
    confirm_name(name.pk, person("4").pk)

    assert list(PersonAlias.objects.values_list("person", "alias")) == [(person("4").pk, "Cy Tester Jr.")]


def test_changing_an_answer_keeps_a_spelling_another_name_needs():
    batch = matched("Cy Tester Jr. - Rivertown Otters", "Cy Tester Jr. - ACL Owls")
    first, second = pending_names(batch)
    for name in (first, second):
        confirm_name(name.id, person("4").pk)

    confirm_name(first.id, person("3").pk)

    assert PersonAlias.objects.filter(alias="Cy Tester Jr.").count() == 2


def test_a_wrong_automatic_link_can_be_corrected():
    name = only(matched("Ben Sample - Springfield Owls"))
    assert name.person == person("3")

    confirm_name(name.pk, person("4").pk)

    name.refresh_from_db()
    assert (name.person, name.decision) == (person("4"), Decision.CONFIRMED)


def test_a_spelling_we_have_is_not_saved_twice():
    batch = matched("Ben  Sample - ACL Owls")

    confirm_name(only(batch).pk, person("3").pk)

    assert not PersonAlias.objects.exists()


def test_a_merged_person_is_never_matched():
    old, new = person("3"), person("4")
    old.merged_into = new
    old.save()
    batch = matched("Ben Sample - Springfield Owls")

    assert only(batch).candidates == []
    with pytest.raises(ImportRefused, match="no person"):
        confirm_name(only(batch).pk, old.pk)


def test_it_says_which_rosters_are_missing():
    with pytest.raises(ImportRefused, match="rosters for 2022 and 2023"):
        match_names(sheet("Ben Sample - Owls", release="2023 Example"))
    with pytest.raises(ImportRefused, match="no year"):
        match_names(sheet("Ben Sample - Owls", release="Example"))


def test_a_finished_import_cannot_change():
    batch = matched("Ben Sample - ACL Owls")
    ImportBatch.objects.filter(pk=batch).update(status=BatchStatus.DISCARDED)

    with pytest.raises(ImportRefused, match="already discarded"):
        match_names(batch)
    with pytest.raises(ImportRefused, match="already discarded"):
        confirm_name(only(batch).pk, person("3").pk)


def test_the_catalog_is_not_touched():
    def rows():
        models = apps.get_app_config("catalog").get_models()
        return {model: list(model.objects.order_by("pk").values()) for model in models}

    before = rows()
    confirm_name(only(matched("Ben Sample - ACL Owls")).pk, person("3").pk)

    assert rows() == before


def test_links_to_check_start_with_the_risky_ones_and_stay_the_same():
    load_register([RegisterPerson(f"5{n}", f"Player Number{n}") for n in range(20)])
    players = tuple(RosterPlayer(f"m{n}", f"5{n}", f"Player Number{n}") for n in range(20))
    load_rosters("baseball", "natstat:milb", [Roster("Larks", "Larks", "Larks", 2025, players)])
    batch = matched(
        *[f"Player Number{n} - Larks" for n in range(18)],
        "Player Number19 - LARKS",  # the team is written differently
        "Ada Example - Rivertown Otters",  # someone else has this name
        "Nobody - Larks",
    )

    links = links_to_check(batch, 5)

    assert [link.printed_name for link in links[:2]] == ["Player Number19", "Ada Example"]
    assert len({link.id for link in links}) == 5
    assert links == links_to_check(batch, 5)
    assert links[1].person.mlb_id == "2"
    assert len(links_to_check(batch, 50)) == 20


def test_more_names_do_not_mean_more_queries():
    def queries(count):
        batch = sheet(*[f"Player Number{n} - Club {n % 7}" for n in range(count)], "Ben Sample - ACL Owls")
        with CaptureQueriesContext(connection) as matching:
            match_names(batch)
        with CaptureQueriesContext(connection) as reading:
            name_counts(batch), pending_names(batch), links_to_check(batch, 50)
        return len(matching), len(reading)

    assert queries(5) == queries(300)
