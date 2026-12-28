"""From a pasted page to the catalog."""

import json

import pytest
from django.apps import apps
from django.db import connection
from django.test.utils import CaptureQueriesContext

from catalog.models import Card, CardPerson, CardTeam, CardVariant, Parallel, Release
from importing import services
from importing.models import BatchStatus, Decision, ImportBatch, ImportName, ImportRow, ImportTeam
from importing.queries import batch_summary, publish_blockers
from importing.services import Answer, ImportRefused
from importing.tests.conftest import ANSWER, PAGE
from people.models import Franchise, Person, PersonAlias, Team
from people.ports import Roster, RosterPlayer
from people.services import load_rosters

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("rosters")]

def ids(model, batch, **printed):
    return list(model.objects.filter(batch=batch, **printed).order_by("pk").values_list("pk", flat=True))


def pending(batch):
    models = (ImportName, ImportTeam)
    return [sorted(m.objects.filter(batch=batch, decision="pending").values_list("pk", flat=True)) for m in models]


def answer_all(batch):
    owls = Team.objects.get(name="Springfield Owls")
    names, teams = pending(batch)
    spelled = ids(ImportTeam, batch, printed_team="Springfeld Owls")
    services.save_answers(
        batch.pk,
        {pk: Answer(new=True) for pk in ids(ImportName, batch, printed_name="Max New")},
        {pk: Answer(id=owls.pk) if pk in spelled else Answer(new=True) for pk in teams},
    )


def catalog():
    models = apps.get_app_config("catalog").get_models()
    return {model: list(model.objects.order_by("pk").values()) for model in models}


def test_the_page_and_the_answer_are_kept(batch):
    batch.refresh_from_db()

    assert (batch.source_text, json.loads(batch.label_answer)) == (PAGE, ANSWER)
    assert batch.sheet.startswith("release: 2025 Example Baseball\nsource: https://example.com/x\n")
    assert batch_summary(batch.pk).must_fix == []


@pytest.mark.parametrize("text", ["", "<p>Nothing here</p>", "1 Ada Example - Owls\0"])
def test_a_page_without_cards_is_refused(text):
    with pytest.raises(ImportRefused):
        services.save_page(text, "Example Site", category_id=1)


def test_a_bad_answer_saves_nothing(batch):
    before = ImportBatch.objects.values().get(pk=batch.pk)

    with pytest.raises(ImportRefused, match="no JSON"):
        services.label_page(batch.pk, "I can't do that")

    assert ImportBatch.objects.values().get(pk=batch.pk) == before


def test_a_team_you_name_counts_as_evidence_for_its_players(batch):
    ben = ImportName.objects.get(batch=batch, printed_name="Ben Sample")
    assert ben.decision == Decision.PENDING

    answer_all(batch)

    ben.refresh_from_db()
    assert (ben.decision, ben.person.display_name) == (Decision.AUTO, "Ben Sample")
    assert pending(batch) == [[], []]


def test_one_new_name_under_two_teams_is_one_new_person(batch):
    answer_all(batch)

    assert Person.objects.filter(display_name="Max New").count() == 1
    assert Team.objects.filter(name__in=("ACL Owls", "FCL Owls"), first_year=2025).count() == 2


def test_team_answers_are_remembered_for_later_sheets(batch):
    answer_all(batch)

    later = services.save_sheet("release: 2025 Other\n## A | base\n1 Ada Example - SPRINGFELD OWLS", "Example Site")
    services.match_names(later.pk)

    assert ImportTeam.objects.get(batch=later).team.name == "Springfield Owls"
    assert ImportName.objects.get(batch=later).decision == Decision.AUTO


def test_changing_an_answer_takes_back_what_it_created(batch):
    answer_all(batch)
    ada = Person.objects.get(display_name="Ada Example")
    owls = Team.objects.get(name="Springfield Owls")

    services.save_answers(
        batch.pk,
        {pk: Answer(typed="1") for pk in ids(ImportName, batch, printed_name="Max New")},
        {pk: Answer(typed="Springfield Owls") for pk in ids(ImportTeam, batch, printed_team="ACL Owls")},
    )

    assert not Person.objects.filter(display_name="Max New").exists()
    assert not Team.objects.filter(name="ACL Owls").exists() and not Franchise.objects.filter(name="ACL Owls").exists()
    assert ImportTeam.objects.get(batch=batch, printed_team="ACL Owls").team == owls
    assert PersonAlias.objects.filter(person=ada, alias="Max New").exists()


def test_a_club_with_a_new_name_is_still_one_club(batch):
    def rename(answer):
        services.save_answers(batch.pk, {}, {pk: answer for pk in ids(ImportTeam, batch, printed_team="ACL Owls")})

    # First created as a club of its own, which the right answer then takes back.
    rename(Answer(new=True))
    rename(Answer(renamed="Springfield Owls"))

    team = ImportTeam.objects.get(batch=batch, printed_team="ACL Owls")
    assert (team.decision, team.team.name, team.team.first_year) == (Decision.CREATED, "ACL Owls", 2025)
    assert team.team.franchise == Franchise.objects.get() and Team.objects.count() == 2

    # The rosters start to use the new name.
    player = RosterPlayer("n1", "1", "Ada Example")
    load_rosters("baseball", "natstat:milb", [Roster("7", "ACL Owls", "ACL Owls", 2026, (player,))])
    assert Franchise.objects.get().name == "ACL Owls" and Team.objects.count() == 2


def test_a_new_name_given_by_mistake_can_be_taken_back(batch):
    acl = ids(ImportTeam, batch, printed_team="ACL Owls")
    with pytest.raises(ImportRefused, match="no teams are called “Nobody”"):
        services.save_answers(batch.pk, {}, {pk: Answer(renamed="Nobody") for pk in acl})
    services.save_answers(batch.pk, {}, {pk: Answer(renamed="Springfield Owls") for pk in acl})

    services.save_answers(batch.pk, {}, {pk: Answer(typed="Springfield Owls") for pk in acl})

    assert Team.objects.get().name == Franchise.objects.get().name == "Springfield Owls"


def test_one_answer_that_cannot_be_used_saves_none(batch):
    names, teams = pending(batch)
    before = (Person.objects.count(), Team.objects.count())

    with pytest.raises(ImportRefused, match="no player with MLB ID 999"):
        services.save_answers(batch.pk, {names[0]: Answer(typed="999")}, {pk: Answer(new=True) for pk in teams})

    assert (Person.objects.count(), Team.objects.count()) == before
    assert pending(batch) == [names, teams]


def test_changing_the_sheet_keeps_decisions_and_asks_only_about_what_is_new(batch):
    answer_all(batch)
    batch.refresh_from_db()

    services.replace_sheet(batch.pk, batch.sheet.replace("Ben Sample", "Dee Other").replace("\n", "\r\n"))
    assert publish_blockers(batch.pk) == ["Match the names and teams first."]
    services.match_names(batch.pk)

    names = ImportName.objects.filter(batch=batch)
    assert set(names.values_list("printed_name", "decision")) == {
        ("Ada Example", "auto"), ("Max New", "created"), ("Dee Other", "pending")
    }  # fmt: skip


def test_publishing_adds_the_whole_release(batch):
    answer_all(batch)

    release = services.publish_import(batch.pk, "Example", "Example Brand")

    assert (release.key, release.year, release.status) == ("2025-example-baseball", 2025, "published")
    cards = Card.objects.filter(set__release=release).order_by("pk")
    assert list(cards.values_list("number", "number_sort", "is_rookie", "marks", "has_autograph")) == [
        ("1", 1, False, ["1st"], False),
        ("2", 2, True, [], False),
        ("3", 3, False, [], False),
        ("DA-1", 1, False, [], True),
    ]
    assert list(Parallel.objects.order_by("pk").values_list("set__name", "name", "print_run", "is_base")) == [
        ("Base Set", "Base", None, True),
        ("Base Set", "Gold", 50, False),
        ("Base Set", "Red", 10, False),
        ("Dual Autographs", "Base", 25, True),
    ]
    assert CardVariant.objects.count() == batch_summary(batch.pk).combinations == 8
    assert [v.card.number for v in CardVariant.objects.filter(parallel__name="Red")] == ["1"]
    assert CardPerson.objects.filter(signed=True).count() == 2
    assert CardTeam.objects.filter(card__number="DA-1").count() == 2

    batch.refresh_from_db()
    assert (batch.status, batch.release) == (BatchStatus.PUBLISHED, release)
    rows = ImportRow.objects.filter(batch=batch, card__isnull=False).order_by("line_no")
    assert [row.card.number for row in rows] == ["1", "2", "3", "DA-1", "DA-1"]


def test_an_error_while_publishing_saves_nothing(batch, monkeypatch):
    answer_all(batch)
    before = catalog()

    def fail(*args):
        raise RuntimeError

    # The last thing it does, when every card is already written.
    monkeypatch.setattr(services, "_point_rows_at_cards", fail)
    with pytest.raises(RuntimeError):
        services.publish_import(batch.pk, "Example", "Example Brand")

    assert catalog() == before
    assert not Release.objects.exists()
    assert ImportBatch.objects.get(pk=batch.pk).status == BatchStatus.IN_REVIEW


def test_publishing_waits_for_every_decision(batch):
    with pytest.raises(ImportRefused, match="6 names and teams still need a decision"):
        services.publish_import(batch.pk, "Example", "Example Brand")


def test_two_players_on_a_card_cannot_be_one_person_on_one_team(batch):
    answer_all(batch)
    ada = Person.objects.get(display_name="Ada Example")
    owls = Team.objects.get(name="Springfield Owls")
    services.save_answers(
        batch.pk,
        {pk: Answer(id=ada.pk) for pk in ids(ImportName, batch, printed_name="Max New")},
        {pk: Answer(id=owls.pk) for pk in ids(ImportTeam, batch, printed_team="FCL Owls")},
    )

    assert publish_blockers(batch.pk) == ["Dual Autographs, card DA-1: Ada Example and Max New can't be the same person."]


def test_a_release_is_published_once_and_a_discarded_sheet_can_be_tried_again(batch):
    services.discard_import(batch.pk)
    again = services.save_page(PAGE, "Example Site", category_id=1, source_url="https://example.com/x")
    services.label_page(again.pk, json.dumps(ANSWER))
    services.match_names(again.pk)
    answer_all(again)
    services.publish_import(again.pk, "Example", "Example Brand")

    with pytest.raises(ImportRefused, match="already published"):
        services.publish_import(again.pk, "Example", "Example Brand")
    other = services.save_sheet("release: 2025 Example Baseball\n## A | base\n1 Ada Example - Springfield Owls", "x")
    services.match_names(other.pk)
    assert publish_blockers(other.pk) == ["2025 Example Baseball is already in the catalog."]


def test_more_cards_do_not_mean_more_queries():
    def queries(count, release):
        cards = "\n".join(f"{n} {release} Player{n} - {release} Club {n % 7}" for n in range(1, count + 1))
        batch = services.save_sheet(f"release: 2025 {release}\n## A | base\nparallels: Gold /5\n{cards}", "x")
        services.match_names(batch.pk)
        names, teams = pending(batch)
        with CaptureQueriesContext(connection) as answering:
            services.save_answers(
                batch.pk, {pk: Answer(new=True) for pk in names}, {pk: Answer(new=True) for pk in teams}
            )
        with CaptureQueriesContext(connection) as publishing:
            services.publish_import(batch.pk, "Example", "Example Brand")
        return len(answering), len(publishing)

    # The first one also adds the maker, and has no earlier answers to compare with.
    queries(7, "Warm-up")
    assert queries(7, "Few") == queries(200, "Many")
