"""Deleting an account, and keeping it deleted."""

from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from django.apps import apps
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import Client
from django.utils import timezone

from accounts.models import Role, User
from inventory.models import Inventory, InventoryItem, InventoryValue, ItemPhoto, Purchase
from inventory.services import tidy_photos
from pricing.models import PricePoint, PriceSource
from privacy.services import delete_user
from shared.errors import Unavailable

pytestmark = pytest.mark.django_db

PASSWORD = "a-long-test-password"
DELETE = "/api/privacy/delete-account"


@pytest.fixture
def fill(versions, store):
    """Gives someone a row in every table that can hold something of a user, and photo files."""

    def fill(user):
        cache.clear()  # tries are counted there
        user.set_password(PASSWORD)
        user.save()
        version, day = versions["1", "Gold Foil"], timezone.now().date()
        EmailAddress.objects.create(user=user, email=user.email, primary=True)
        inventory = Inventory.objects.create(user=user, name="Main")
        purchase = Purchase.objects.create(user=user, total_cost=5)
        item = InventoryItem.objects.create(user=user, inventory=inventory, variant_id=version, purchase=purchase)
        InventoryValue.objects.create(
            inventory=inventory, as_of=day, market_value=5, cost_basis=0, priced_items=1, unpriced_items=0
        )
        manual = PriceSource.objects.get(code="manual")
        PricePoint.objects.create(owner=user, variant_id=version, source=manual, price=5, as_of=day)
        ItemPhoto.objects.create(item=item, side="front", storage_key=f"photos/{user.pk}/a", size=9)
        for name in (f"photos/{user.pk}/a.jpg", f"photos/{user.pk}/a-small.jpg", f"incoming/{user.pk}/b.jpg"):
            store.put(name, b"picture")
        return user

    return fill


@pytest.fixture
def mine(fill, user):
    return fill(user)


@pytest.fixture
def theirs(fill, other_user):
    return fill(other_user)


def signed_in(user):
    browser = Client()
    browser.force_login(user)
    return browser


def send(browser, password=PASSWORD):
    return browser.post(DELETE, {"password": password}, content_type="application/json")


def rows():
    """How many rows every table has, without the sessions."""
    models = [model for model in apps.get_models() if model is not Session]
    return {model._meta.db_table: model._default_manager.count() for model in models}


def files_of(user_id, store):
    return [name for name in store.saved if name.startswith((f"photos/{user_id}/", f"incoming/{user_id}/"))]


def test_nothing_of_the_user_is_left(fill, theirs, store, django_capture_on_commit_callbacks):
    before = rows()
    mine = fill(User.objects.create_user("collector", "collector@example.com"))
    pk = mine.pk
    first, second, stranger = signed_in(mine), signed_in(mine), signed_in(theirs)

    with django_capture_on_commit_callbacks(execute=True):
        response = send(first)

    assert response.status_code == 204, response.content
    assert rows() == before
    assert not files_of(pk, store)
    assert len(files_of(theirs.pk, store)) == 3
    # Both of their browsers are signed out, and the other user is not.
    assert [browser.get("/api/inventory").status_code for browser in (first, second, stranger)] == [401, 401, 200]
    assert {session.get_decoded().get("_auth_user_id") for session in Session.objects.all()} == {str(theirs.pk)}


def test_a_browser_that_still_had_to_confirm_an_address_is_forgotten_too(user, other_user):
    for each in (user, other_user):
        each.set_password(PASSWORD)
        each.save()
        body = {"username": each.username, "password": PASSWORD}
        Client().post("/api/auth/browser/v1/auth/login", body, content_type="application/json")
    assert Session.objects.count() == 2

    delete_user(user)

    assert other_user.username in str(Session.objects.get().get_decoded())


def test_every_table_that_points_at_a_user_is_filled(mine, tables):
    """A new table with something of a user fails here until `fill` has it, so that deleting it is tested too."""
    empty = {model._meta.db_table for model in tables if not model._default_manager.exists()}
    # Only an admin has rows in the first. The second is written when an email is sent, and goes with the email.
    assert empty == {"django_admin_log", "account_emailconfirmation"}


@pytest.mark.parametrize("password", ["", "wrong"])
def test_a_wrong_password_deletes_nothing(mine, store, password):
    before = rows()

    response = send(signed_in(mine), password)

    assert (response.status_code, response.json()["detail"]) == (409, "That isn’t your password.")
    assert rows() == before and len(store.saved) == 3


def test_guessing_the_password_is_limited(mine):
    browser = signed_in(mine)

    answers = [send(browser, "wrong").json()["detail"] for _ in range(11)]

    assert answers[9] != answers[10] and "Too many tries" in answers[10]
    assert "Too many tries" in send(browser).json()["detail"]
    assert User.objects.filter(pk=mine.pk).exists()


def test_an_admin_is_not_deleted(mine):
    User.objects.filter(pk=mine.pk).update(role=Role.ADMIN)

    assert send(signed_in(mine)).status_code == 409
    assert User.objects.filter(pk=mine.pk).exists()


def test_an_admin_can_delete_an_account_for_someone(mine, theirs, store, capsys, django_capture_on_commit_callbacks):
    pk = mine.pk
    call_command("delete_account", "Collector")
    assert "Add --yes" in capsys.readouterr().out
    assert User.objects.filter(pk=pk).exists()

    with django_capture_on_commit_callbacks(execute=True):
        call_command("delete_account", "COLLECTOR@example.com", "--yes")

    assert list(User.objects.all()) == [theirs]
    assert not files_of(pk, store) and any(name.startswith(f"deleted/{pk}/") for name in store.saved)
    with pytest.raises(CommandError, match="Nobody has"):
        call_command("delete_account", "collector", "--yes")
    User.objects.filter(pk=theirs.pk).update(role=Role.ADMIN)
    with pytest.raises(CommandError, match="nobody to run it"):
        call_command("delete_account", "someone-else", "--yes")


def test_closing_an_account_deletes_nothing(mine, theirs, store):
    before, browser, stranger = rows(), signed_in(mine), signed_in(theirs)

    call_command("close_account", "collector")

    assert rows() == before and len(files_of(mine.pk, store)) == 3
    assert [each.get("/api/inventory").status_code for each in (browser, stranger)] == [401, 200]
    call_command("close_account", "collector", "--undo")
    assert browser.get("/api/inventory").status_code == 200


def test_an_admins_account_is_not_closed(mine):
    User.objects.filter(pk=mine.pk).update(role=Role.ADMIN)

    with pytest.raises(CommandError, match="nobody to run it"):
        call_command("close_account", "collector")
    assert User.objects.get().is_active


def test_nothing_is_deleted_when_it_cannot_be_written_down(mine, store, monkeypatch):
    def broken(*_):
        raise Unavailable("secret reason")

    monkeypatch.setattr(store, "save_file", broken)
    before = rows()

    response = send(signed_in(mine))

    assert response.status_code == 503 and b"secret" not in response.content
    assert rows() == before and len(store.saved) == 3


def test_a_site_without_a_photo_store(mine, monkeypatch):
    monkeypatch.setattr("config.photos.photo_store", lambda: None)

    assert send(signed_in(mine)).status_code == 204
    assert not User.objects.exists()


def test_files_that_were_not_deleted_go_the_next_night(mine, store, monkeypatch, django_capture_on_commit_callbacks):
    """Also when nobody else has a photo, which otherwise stops tidy_photos."""
    delete, pk = store.delete, mine.pk

    def broken(_):
        raise Unavailable("no answer")

    monkeypatch.setattr(store, "delete", broken)
    with django_capture_on_commit_callbacks(execute=True):
        assert send(signed_in(mine)).status_code == 204
    assert len(files_of(pk, store)) == 3

    monkeypatch.setattr(store, "delete", delete)
    assert tidy_photos(timezone.now()) == 2
    assert files_of(pk, store) == [f"incoming/{pk}/b.jpg"]  # R2 deletes these itself


def test_an_old_backup_does_not_bring_an_account_back(mine, theirs, store, capsys, django_capture_on_commit_callbacks):
    pk, made = mine.pk, mine.created_at
    with django_capture_on_commit_callbacks(execute=True):
        send(signed_in(mine))
    # The backup has the account, and its photos were put back too.
    User.objects.create(pk=pk, username="collector", email="collector@example.com")
    User.objects.filter(pk=pk).update(created_at=made)
    store.put(f"photos/{pk}/a.jpg", b"picture")
    tidy_photos(timezone.now())
    assert files_of(pk, store)

    call_command("delete_again")
    assert "1 accounts to delete again. Add --yes" in capsys.readouterr().out
    assert User.objects.filter(pk=pk).exists()

    with django_capture_on_commit_callbacks(execute=True):
        call_command("delete_again", "--yes")
    assert list(User.objects.all()) == [theirs]
    assert not files_of(pk, store)


def test_a_new_account_with_the_number_of_a_deleted_one_stays(mine, store, capsys):
    pk, made = mine.pk, mine.created_at
    send(signed_in(mine))
    User.objects.create(pk=pk, username="new", email="new@example.com")
    User.objects.filter(pk=pk).update(created_at=made + timedelta(microseconds=1))

    call_command("delete_again", "--yes")

    assert "Deleted 0 accounts again" in capsys.readouterr().out
    assert User.objects.filter(pk=pk).exists()
