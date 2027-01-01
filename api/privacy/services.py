"""Deleting an account with everything that belongs to it."""

from django.contrib.sessions.models import Session
from django.db import connection, transaction
from django.utils import timezone

from accounts.models import User
from inventory.ports import photo_store
from inventory.rules.photos import deleted_name
from inventory.services import delete_files_of
from privacy.queries import accounts_to_delete_again
from shared.errors import Refused


def delete_account(user: User, password: str) -> None:
    if not user.check_password(password):
        raise Refused("That isn’t your password.")
    delete_user(user)


def delete_user(user: User) -> None:
    """Without a password, so only for an admin's command."""
    if user.is_staff:
        raise Refused("An admin’s account can’t be deleted here, because the site would have nobody to run it.")
    _delete(user.pk)


def delete_again() -> int:
    """After a backup is put back, deletes the accounts in it that were already deleted. Returns how many."""
    users = accounts_to_delete_again()
    for user in users:
        _delete(user.pk)
    return len(users)


def _delete(user_id: int) -> None:
    """All of the rows, or none of them. The photo files go once that is certain. If the photo store doesn't
    answer then, tidy_photos deletes them later."""
    store = photo_store()
    with transaction.atomic():
        # The lock makes a card or photo that is being added right now wait, and then fail.
        user = User.objects.select_for_update().filter(pk=user_id).first()
        if user is None:  # deleted a moment ago, in another window
            return
        deleted = deleted_name(user.pk, user.created_at)
        _end_sessions(user_id)
        user.delete()
        # Now instead of at the end, because only an account that can be deleted may be written down as deleted.
        connection.check_constraints()
        if store:
            store.save_file(deleted, b"")
            transaction.on_commit(lambda: delete_files_of(user_id), robust=True)


def _end_sessions(user_id: int) -> None:
    """A session holds the name or email that someone signed in with, and no column says whose it is."""
    sessions = Session.objects.filter(expire_date__gt=timezone.now()).iterator()
    # The second is there from the moment the password was right, before they confirmed their address.
    keys = ("_auth_user_id", "account_authentication_methods_user")
    theirs = [each.pk for each in sessions if str(user_id) in map(each.get_decoded().get, keys)]
    Session.objects.filter(pk__in=theirs).delete()
