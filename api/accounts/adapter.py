"""What allauth says about the signed-in user, and how it sends emails."""

import dataclasses

from allauth.account.adapter import DefaultAccountAdapter
from allauth.headless.adapter import DefaultHeadlessAdapter
from django.conf import settings

from accounts.models import COUNT_GRADING_FEES, Theme
from accounts.services import send_later


class AccountAdapter(DefaultAccountAdapter):
    def send_mail(self, template_prefix, email, context):
        """Without allauth's own `current_site`, which would show people the address of the API."""
        ours = {
            "web_origin": settings.WEB_ORIGIN,
            "forgot_password_url": settings.HEADLESS_FRONTEND_URLS["account_reset_password"],
        }
        send_later(self.render_mail(template_prefix, email, {**ours, **context}))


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
