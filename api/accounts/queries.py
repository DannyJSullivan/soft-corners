from django.db.models import Q

from accounts.models import User
from shared.errors import NotFound


def find_user(name: str) -> User:
    """By username or email, the way they sign in. A username has no @, so this is never two people."""
    user = User.objects.filter(Q(username__iexact=name) | Q(email__iexact=name)).first()
    if user is None:
        raise NotFound(f"Nobody has the username or email {name}.")
    return user
