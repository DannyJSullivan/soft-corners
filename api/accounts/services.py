from django.db.models import F, Func, JSONField, Value

from accounts.models import User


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
