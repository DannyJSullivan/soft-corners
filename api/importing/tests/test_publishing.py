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
from importing.services import Answer, ImportRefused, OldName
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


def test_an_old_name_of_a_club_is_reused_on_later_sheets(batch):
    (acl,) = ids(ImportTeam, batch, printed_team="ACL Owls")
    services.save_answers(batch.pk, {}, {acl: Answer(old=OldName("Springfield Owls", 1932, 1957))})

    row = ImportTeam.objects.get(pk=acl)
    assert (row.decision, row.team.name, row.team.first_year, row.team.last_year) == ("created", "ACL Owls", 1932, 1957)
    assert row.team.franchise == Franchise.objects.get()

    later = services.save_sheet("release: 2025 Later\n## A | base\n1 Old Timer - ACL Owls", "Example Site")
    services.match_names(later.pk)
    again = ImportTeam.objects.get(batch=later)
    assert (again.decision, again.team) == (Decision.AUTO, row.team)

    # Given by mistake, it can be taken back once nothing else uses it.
    services.save_answers(later.pk, {}, {again.pk: Answer(typed="Springfield Owls")})
    services.save_answers(batch.pk, {}, {acl: Answer(typed="Springfield Owls")})
    assert Team.objects.get().name == "Springfield Owls"


@pytest.mark.parametrize(
    ("old", "why"),
    [
        (OldName("", 1932, 1957), "type another name of the club"),
        (OldName("Nobody", 1932, 1957), "no teams are called “Nobody”"),
        (OldName("Springfield Owls", None, 1957), "type the first and last year"),
        (OldName("Springfield Owls", 1932, None), "type the first and last year"),
        (OldName("Springfield Owls", 1957, 1932), "from the first to the last"),
        (OldName("Springfield Owls", 32, 57), "between 1850 and 2025"),
        (OldName("Springfield Owls", 1932, 2026), "between 1850 and 2025"),
    ],
)
def test_an_old_name_needs_its_club_and_its_years(batch, old, why):
    (acl,) = ids(ImportTeam, batch, printed_team="ACL Owls")

    with pytest.raises(ImportRefused, match=f"^ACL Owls: .*{why}"):
        services.save_answers(batch.pk, {}, {acl: Answer(old=old)})

    assert Team.objects.count() == 1 and ImportTeam.objects.get(pk=acl).decision == Decision.PENDING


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


VARIED = """\
release: 2025 Example Varied

## Photo Variations | variation | varies Base Set
1 Ada Example - Springfield Owls
2 Ada Example - Springfield Owls
3 [Team Card] - Springfield Owls
9 Ben Sample - Springfield Owls

## Base Set | base
parallels: Confetti [found in: Example Mega; Example Tin], Red /10 [only: 1]
1 Ada Example - Springfield Owls
2 Ben Sample - Springfield Owls
3 [Team Card] - Springfield Owls
4 [League Leaders] Ada Example - Springfield Owls
Ben Sample - no team
5 [Checklist] - no team
"""


def varied(text=VARIED):
    batch = services.save_sheet(text, "Example Site")
    services.match_names(batch.pk)
    return batch


def test_a_name_without_a_team_waits_and_no_team_is_not_a_team():
    batch = varied()

    assert list(ImportTeam.objects.filter(batch=batch).values_list("printed_team", "decision")) == [
        ("Springfield Owls", "auto")
    ]
    waiting = ImportName.objects.filter(batch=batch, decision=Decision.PENDING)
    assert list(waiting.values_list("printed_name", "printed_team")) == [("Ben Sample", "")]
    assert batch_summary(batch.pk).teams == 1


def test_a_team_only_on_a_team_card_is_reviewed_too():
    batch = varied("release: 2025 Example\n## A | base\n1 Ada Example - Springfield Owls\n2 [Team Card] - ACL Owls")

    assert publish_blockers(batch.pk) == ["1 names and teams still need a decision."]
    services.replace_sheet(batch.pk, "release: 2025 Example\n## A | base\n1 Ada Example - Springfield Owls")
    assert not ImportTeam.objects.filter(batch=batch, printed_team="ACL Owls").exists()


def test_a_question_mark_stops_publishing():
    batch = varied("release: 2025 Example\n## A | base\n1 [Leaders] Ada Example - Springfield Owls\nBen Sample - ?")

    (blocker,) = publish_blockers(batch.pk)
    assert "doesn't say the team of Ben Sample" in blocker


def test_two_players_without_a_team_cannot_be_one_person():
    batch = varied("release: 2025 Example\n## A | base\n1 [Duo] Ada Example - no team\nBen Sample - no team")
    ada = Person.objects.get(display_name="Ada Example")
    services.save_answers(batch.pk, {pk: Answer(id=ada.pk) for pk in ids(ImportName, batch)}, {})

    assert publish_blockers(batch.pk) == ["A, card 1: Ada Example and Ben Sample can't be the same person."]


def test_variations_titles_and_cards_without_a_player_or_team_are_published():
    batch = varied()
    services.save_answers(batch.pk, {pk: Answer(typed="2") for pk in ids(ImportName, batch, printed_team="")}, {})

    services.publish_import(batch.pk, "Example", "Example Brand")

    base, photo = (Card.objects.filter(set__name=name).order_by("pk") for name in ("Base Set", "Photo Variations"))
    assert photo[0].set.parent_set == base[0].set and base[0].set.parent_set is None
    # 2 shows someone else, and there is no regular 9.
    linked = {card.number: card.variation_of_card for card in photo.select_related("variation_of_card")}
    assert linked == {"1": base.get(number="1"), "2": None, "3": base.get(number="3"), "9": None}
    assert set(photo.values_list("variation_label", flat=True)) == {""}
    assert dict(base.values_list("number", "title")) == {
        "1": None, "2": None, "3": "Team Card", "4": "League Leaders", "5": "Checklist"
    }  # fmt: skip

    def teams(number):
        rows = CardTeam.objects.filter(card=base.get(number=number))
        return list(rows.values_list("team__name", "person__display_name"))

    assert teams("3") == [("Springfield Owls", None)]
    assert teams("4") == [("Springfield Owls", "Ada Example")]
    assert teams("5") == []
    assert CardPerson.objects.filter(card=base.get(number="4")).count() == 2
    assert dict(Parallel.objects.filter(set__name="Base Set").values_list("name", "found_in")) == {
        "Base": [], "Confetti": ["Example Mega", "Example Tin"], "Red": []
    }  # fmt: skip
    assert CardVariant.objects.count() == batch_summary(batch.pk).combinations == 4 + 5 + 5 + 1
    assert not ImportRow.objects.filter(batch=batch, parsed__type="card", card=None).exists()


def test_more_variations_do_not_mean_more_queries():
    def queries(count):
        cards = "\n".join(f"{n} Ada Example - Springfield Owls" for n in range(1, count + 1))
        sets = [f"## Set {n} | variation | varies Base Set\n{cards}" for n in range(count)]
        batch = varied("\n".join([f"release: 2025 Example {count}", f"## Base Set | base\n{cards}", *sets]))
        with CaptureQueriesContext(connection) as publishing:
            services.publish_import(batch.pk, "Example", "Example Brand")
        return len(publishing)

    queries(1)
    assert queries(2) == queries(20)
