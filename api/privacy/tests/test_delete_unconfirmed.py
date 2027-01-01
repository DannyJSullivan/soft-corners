"""Every night, the accounts that nobody confirmed are deleted, and no others."""

from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from django.core.management import CommandError, call_command
from django.utils import timezone

from accounts.models import Role, User
from privacy import services
from shared.errors import Unavailable

pytestmark = pytest.mark.django_db


def account(name, days=8, verified=False, **fields):
    """Made by signing up so many days ago. `verified` is None for an account without a saved address."""
    user = User.objects.create_user(name, f"{name}@example.com", "a-long-test-password", **fields)
    User.objects.filter(pk=user.pk).update(created_at=timezone.now() - timedelta(days=days))
    if verified is not None:
        EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=verified)
    return user


def names():
    return set(User.objects.values_list("username", flat=True))


def test_only_accounts_that_were_never_confirmed_or_used_go(store, capsys, django_capture_on_commit_callbacks):
    now = timezone.now()
    gone = [account("old"), account("older", days=400)]
    account("new", days=6.9)
    account("confirmed", verified=True)
    account("signed-in", last_login=now - timedelta(days=5))  # from before confirming was a must
    account("admin", role=Role.ADMIN)
    account("made-by-hand", verified=None)
    User.objects.create_superuser("superuser", "superuser@example.com", "a-long-test-password")
    User.objects.update_or_create(username="superuser", defaults={"created_at": now - timedelta(days=99)})
    account("former-admin", verified=None, last_login=now)
    account("closed", is_active=False)
    EmailAddress.objects.create(user=account("two", verified=True), email="other@example.com")
    kept = names() - {"old", "older"}
    store.put(f"incoming/{gone[0].pk}/b.jpg", b"picture")

    with django_capture_on_commit_callbacks(execute=True):
        call_command("delete_unconfirmed")

    assert names() == kept and len(kept) == 9
    assert "Deleted 2 accounts" in capsys.readouterr().out
    # Written down like any deleted account, and no files are left.
    assert {name.split("/")[0] for name in store.saved} == {"deleted"}
    assert {int(name.split("/")[1]) for name in store.saved} == {user.pk for user in gone}


def test_someone_who_confirms_at_the_last_moment_stays():
    user = account("just-in-time")
    before = services.never_confirmed(timezone.now())
    EmailAddress.objects.filter(user=user).update(verified=True)

    assert not services._delete(user.pk, before)
    assert names() == {"just-in-time"}


def test_nothing_goes_while_the_photo_store_does_not_answer(store, monkeypatch):
    account("old")

    def broken(name, body):
        raise Unavailable("R2 is not answering")

    monkeypatch.setattr(store, "save_file", broken)
    with pytest.raises(CommandError, match="R2"):
        call_command("delete_unconfirmed")

    assert names() == {"old"}


def test_an_address_and_name_are_free_again():
    account("old")
    call_command("delete_unconfirmed")
    assert account("old").pk
