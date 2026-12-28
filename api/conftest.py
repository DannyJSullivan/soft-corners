"""Rows and helpers that the tests of several features share."""

import importlib
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction

from catalog.models import Card, CardSet, CardVariant, Manufacturer, Parallel, Release, SetKind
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
def admin_site(settings, monkeypatch):
    """The settings the admin site's own container uses."""
    monkeypatch.setenv("ADMIN_ORIGIN", ADMIN_ORIGIN)
    admin_settings = importlib.import_module("config.admin_settings")
    for name, value in vars(admin_settings).items():
        if name.isupper() and value != getattr(api_settings, name, None):
            setattr(settings, name, value)
