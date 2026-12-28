import pytest
from django.db.models import ProtectedError, RestrictedError

from catalog.models import (
    Card,
    CardPerson,
    CardSearch,
    CardSet,
    CardTeam,
    CardVariant,
    Grader,
    GraderGrade,
    Parallel,
    Release,
    SetKind,
)
from conftest import refused_by
from people.models import Person


def test_a_card_cannot_have_a_parallel_from_another_set(base, make_set):
    other = make_set("other")

    with refused_by("card_variant_parallel_in_set"):
        CardVariant.objects.create(set=base.set, card=base.card, parallel=other.parallel)
    with refused_by("card_variant_card_in_set"):
        CardVariant.objects.create(set=other.set, card=base.card, parallel=other.parallel)


def test_a_card_has_each_parallel_once(base):
    with refused_by("card_variant_key"):
        CardVariant.objects.create(set=base.set, card=base.card, parallel=base.parallel)


def test_a_set_has_one_base_parallel(base):
    with refused_by("one_base_parallel_per_set"):
        Parallel.objects.create(set=base.set, name="Also base", is_base=True)


def test_a_print_run_is_never_zero(base):
    with refused_by("parallel_print_run_check"):
        Parallel.objects.create(set=base.set, name="X-Fractor", print_run=0)
    with refused_by("card_variant_print_run_check"):
        CardVariant.objects.filter(pk=base.variant.pk).update(print_run=0)


def test_a_card_number_is_used_once_unless_it_is_a_variation(base):
    Card.objects.create(set=base.set, number="1", variation_label="Holiday", variation_of_card=base.card)

    with refused_by("card_key"):
        Card.objects.create(set=base.set, number="1")


def test_a_variation_set_names_the_set_it_varies(release):
    with refused_by("card_set_variation_has_parent"):
        CardSet.objects.create(release=release, key="holiday", name="Holiday", kind=SetKind.VARIATION)


def test_a_set_kind_must_be_known(release):
    with refused_by("card_set_kind_check"):
        CardSet.objects.create(release=release, key="sticker", name="Stickers", kind="sticker")


def test_a_team_goes_with_a_player_who_is_on_the_card(base, team, person):
    with refused_by("card_team_person_on_card"):
        CardTeam.objects.create(card=base.card, team=team, person=person)


def test_a_team_card_lists_each_team_once(base, team):
    CardTeam.objects.create(card=base.card, team=team)

    with refused_by("card_team_key"):
        CardTeam.objects.create(card=base.card, team=team)


def test_a_leaders_card_has_several_people(base, team, person):
    second = Person.objects.create(display_name="Second Example")
    for position, player in enumerate([person, second]):
        CardPerson.objects.create(card=base.card, position=position, person=player, printed_name="x")
        CardTeam.objects.create(card=base.card, team=team, person=player)

    with refused_by("card_person_key"):
        CardPerson.objects.create(card=base.card, position=2, person=person, printed_name="x")


def test_deleting_a_release_takes_everything_in_it(base, release, team, person):
    CardPerson.objects.create(card=base.card, position=0, person=person, printed_name="x")
    CardTeam.objects.create(card=base.card, team=team, person=person)
    variations = CardSet.objects.create(
        release=release, key="holiday", name="Holiday", kind=SetKind.VARIATION, parent_set=base.set
    )
    Card.objects.create(set=variations, number="1", variation_of_card=base.card)

    release.delete()

    assert not Release.objects.exists()
    assert not CardVariant.objects.exists()
    assert Person.objects.filter(pk=person.pk).exists()


def test_a_parallel_or_person_in_use_cannot_be_deleted(base, person):
    CardPerson.objects.create(card=base.card, position=0, person=person, printed_name="x")

    with pytest.raises(RestrictedError):
        base.parallel.delete()
    with pytest.raises(ProtectedError):
        person.delete()


def test_search_text_is_indexed_by_the_database(base, release):
    CardSearch.objects.create(
        card=base.card,
        category_id=release.category_id,
        release_id=release.id,
        year=2026,
        number="1",
        doc="2026 test jose example",
    )

    assert CardSearch.objects.filter(tsv="jose").exists()


@pytest.mark.django_db
def test_the_grading_companies_are_loaded():
    counts = {
        grader.code: grader.gradergrade_set.count() for grader in Grader.objects.order_by("sort_order")
    }

    assert counts == {"PSA": 20, "BGS": 21, "BVG": 21, "SGC": 21, "CGC": 22, "TAG": 19}
    assert GraderGrade.objects.get(code="psa-8.5").grade == 8.5
    assert GraderGrade.objects.get(code="psa-auth").grade is None


@pytest.mark.django_db
def test_a_grade_is_between_1_and_10_and_a_slab_link_has_a_place_for_the_number():
    with refused_by("grader_grade_grade_check"):
        GraderGrade.objects.filter(code="psa-10").update(grade=11)
    with refused_by("grader_cert_url_check"):
        Grader.objects.filter(code="PSA").update(cert_url="https://example.com/")
