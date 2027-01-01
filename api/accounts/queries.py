from django.conf import settings
from django.core import signing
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


def is_email_taken(email: str, user: User) -> bool:
    """Whether someone else has it."""
    return User.objects.filter(email=email).exclude(pk=user.pk).exists()


def sign_new_email(user: User, email: str) -> str:
    """The key of a link that changes their address. The new address is only in there, and in no table, so that it
    counts for nothing until it is confirmed."""
    return signing.dumps(email, salt=_salt(user))


def find_new_email(user: User, key: str) -> str:
    """The address that a link would give this user. Nobody else can use their link."""
    try:
        email = signing.loads(key, salt=_salt(user), max_age=settings.ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS * 86400)
    except signing.BadSignature:  # also when it is too old
        email = None
    if email is None or is_email_taken(email, user):
        raise NotFound("This link doesn’t work any more.")
    return email


def _salt(user: User) -> str:
    """With a new address or a new password, every link from before stops working."""
    return f"change-email:{user.pk}:{user.email}:{user.password}"
