"""Rows and helpers that the tests of several features share."""

import importlib
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction

from catalog.models import Card, CardSet, CardVariant, Manufacturer, Parallel, Release, SetKind
from catalog.ports import NewCard, NewParallel, NewPerson, NewRelease, NewSet
from catalog.services import add_release
from config import settings as api_settings
from people.models import Category, Franchise, Person, Team

ADMIN_ORIGIN = "https://admin.example"


@contextmanager
def refused_by(rule):
    """The database itself must refuse what happens inside, because of the named rule."""
    with pytest.raises(IntegrityError, match=rf'"{rule}"'), transaction.atomic():
        yield
        # Some rules wait until the end of the transaction. This checks them now.
        connection.check_constraints()


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user("collector", "collector@example.com")


@pytest.fixture
def other_user(db):
    return get_user_model().objects.create_user("someone-else", "someone.else@example.com")


@pytest.fixture
def team(db):
    baseball = Category.objects.get(code="baseball")
    franchise = Franchise.objects.create(category=baseball, name="Test Club")
    return Team.objects.create(franchise=franchise, name="Test Club", first_year=2000)


@pytest.fixture
def person(db):
    return Person.objects.create(display_name="José Example")


@pytest.fixture
def release(team):
    return Release.objects.create(
        key="2026-test",
        category=team.franchise.category,
        manufacturer=Manufacturer.objects.create(name="Test Maker"),
        brand="Test",
        name="2026 Test",
        year=2026,
        season_label="2026",
    )


@pytest.fixture
def make_set(release):
    """Makes a set holding one card in its base parallel."""

    def make(key):
        card_set = CardSet.objects.create(release=release, key=key, name=key, kind=SetKind.BASE)
        card = Card.objects.create(set=card_set, number="1")
        parallel = Parallel.objects.create(set=card_set, name="Base", is_base=True)
        variant = CardVariant.objects.create(set=card_set, card=card, parallel=parallel)
        return SimpleNamespace(set=card_set, card=card, parallel=parallel, variant=variant)

    return make


@pytest.fixture
def base(make_set):
    return make_set("base")


@pytest.fixture
def versions(team):
    """The ID of every version in a small published release, by card number and parallel."""
    ada, ben = (Person.objects.create(display_name=name) for name in ("Ada Exámple", "Ben Sampler"))
    owls = Team.objects.create(franchise=team.franchise, name="Old Owls", first_year=1990, last_year=1999)
    cards = (
        NewCard("1", True, (), (NewPerson(ada.pk, "Ada Exámple", team.pk),)),
        NewCard("2", False, (), (NewPerson(ben.pk, "Ben Sampler", owls.pk),)),
        NewCard("10", False, (), (NewPerson(ben.pk, "Ben Sampler", owls.pk), NewPerson(ada.pk, "Ada Exámple", team.pk))),
    )
    numbers = frozenset(card.number for card in cards)
    parallels = (NewParallel("Gold Foil", 50, numbers), NewParallel("Refractor", None, numbers))
    card_set = NewSet("Base Set", "base", None, parallels, cards)
    category = team.franchise.category_id
    add_release(NewRelease(category, "Maker", "Brand", "2026 Brand Series 1", 2026, "2026", None, (card_set,)))
    rows = CardVariant.objects.values_list("card__number", "parallel__name", "pk")
    return {(number, parallel): pk for number, parallel, pk in rows}


@pytest.fixture
def admin_site(settings, monkeypatch):
    """The settings the admin site's own container uses."""
    monkeypatch.setenv("ADMIN_ORIGIN", ADMIN_ORIGIN)
    admin_settings = importlib.import_module("config.admin_settings")
    for name, value in vars(admin_settings).items():
        if name.isupper() and value != getattr(api_settings, name, None):
            setattr(settings, name, value)
