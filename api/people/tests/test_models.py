import pytest
from django.db import connection

from conftest import refused_by
from people.models import Category, Person, PersonExternalId


@pytest.mark.django_db
def test_a_category_is_a_sport_or_a_card_game():
    with refused_by("category_kind_check"):
        Category.objects.create(code="stamps", name="Stamps", kind="stamps")


def test_an_outside_id_belongs_to_one_person(person):
    PersonExternalId.objects.create(person=person, source="mlbam", external_id="691777")
    other = Person.objects.create(display_name="Another Person")

    with refused_by("person_external_id_key"):
        PersonExternalId.objects.create(person=other, source="mlbam", external_id="691777")


def test_a_person_cannot_be_merged_into_themselves(person):
    with refused_by("person_not_merged_into_self"):
        Person.objects.filter(pk=person.pk).update(merged_into=person)


@pytest.mark.django_db
def test_norm_ignores_accents_and_capitals():
    with connection.cursor() as cursor:
        cursor.execute("SELECT norm('José RAMÍREZ')")
        assert cursor.fetchone() == ("jose ramirez",)
