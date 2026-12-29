"""What allauth says about the signed-in user."""

import dataclasses

from allauth.headless.adapter import DefaultHeadlessAdapter

from accounts.models import Theme


class HeadlessAdapter(DefaultHeadlessAdapter):
    """Adds the theme to the session check, so that no page has to ask for it separately."""

    def get_user_dataclass(self):
        about = {"description": "The saved theme. Left out until they choose one.", "example": Theme.DARK.value}
        theme = ("theme", str | None, dataclasses.field(default=None, metadata=about))
        return dataclasses.make_dataclass("User", [theme], bases=(super().get_user_dataclass(),))

    def user_as_dataclass(self, user):
        return dataclasses.replace(super().user_as_dataclass(user), theme=user.preferences.get("theme"))
