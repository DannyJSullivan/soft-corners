from django.db.models import F, Func, JSONField, Value

from accounts.models import User
from shared.errors import Refused


def save_preference(user: User, name: str, value: object) -> None:
    """Changes one preference and leaves the others, in one step, so that two changes at once both stay."""
    joined = Func(
        F("preferences"),
        Value({name: value}, JSONField()),
        template="(%(expressions)s)",
        arg_joiner=" || ",
        output_field=JSONField(),
    )
    User.objects.filter(pk=user.pk).update(preferences=joined)
    user.preferences = {**user.preferences, name: value}


def close_account(user: User) -> None:
    """Signs them out everywhere and keeps them out. Deletes nothing, so that evidence stays."""
    if user.is_staff:
        raise Refused("An admin’s account can’t be closed, because the site would have nobody to run it.")
    User.objects.filter(pk=user.pk).update(is_active=False)


def reopen_account(user: User) -> None:
    User.objects.filter(pk=user.pk).update(is_active=True)
