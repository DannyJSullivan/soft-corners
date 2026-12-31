from accounts.models import User
from inventory.ports import photo_store
from inventory.rules.photos import DELETED, deleted_name, owner


def accounts_to_delete_again() -> list[User]:
    """Accounts that are in the database, although they were deleted. Only an old backup can bring them back."""
    store = photo_store()
    deleted = store.files(DELETED) if store else {}
    users = User.objects.filter(pk__in={owner(name) for name in deleted}).order_by("pk")
    # A new account can get the number of a deleted one after a backup is put back, but not the time it was made.
    return [user for user in users if deleted_name(user.pk, user.created_at) in deleted]
