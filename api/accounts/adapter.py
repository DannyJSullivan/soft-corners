"""What allauth says about the signed-in user."""

import dataclasses

from allauth.headless.adapter import DefaultHeadlessAdapter

from accounts.models import COUNT_GRADING_FEES, Theme


class HeadlessAdapter(DefaultHeadlessAdapter):
    """Adds the preferences that every page needs to the session check, so that no page has to ask for them
    separately."""

    def get_user_dataclass(self):
        theme = {"description": "The saved theme. Left out until they choose one.", "example": Theme.DARK.value}
        fees = {"description": "Whether grading fees are part of what a card cost.", "example": True}
        added = [
            ("theme", str | None, dataclasses.field(default=None, metadata=theme)),
            (COUNT_GRADING_FEES, bool, dataclasses.field(default=True, metadata=fees)),
        ]
        return dataclasses.make_dataclass("User", added, bases=(super().get_user_dataclass(),))

    def user_as_dataclass(self, user):
        saved = {
            "theme": user.preferences.get("theme"),
            COUNT_GRADING_FEES: user.preferences.get(COUNT_GRADING_FEES, True),
        }
        return dataclasses.replace(super().user_as_dataclass(user), **saved)
