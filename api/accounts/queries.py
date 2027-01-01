from django.db.models import Q

from accounts.models import User
from shared.errors import NotFound


def find_user(name: str) -> User:
    """By username or email, the way they sign in. A username has no @, so this is never two people."""
    user = User.objects.filter(Q(username__iexact=name) | Q(email__iexact=name)).first()
    if user is None:
        raise NotFound(f"Nobody has the username or email {name}.")
    return user


def people_to_email(after: int = 0) -> list[tuple[int, str]]:
    """The number and email of everyone with a higher account number. Closed accounts too, because we still have
    their data."""
    return list(User.objects.filter(pk__gt=after).order_by("pk").values_list("pk", "email"))
