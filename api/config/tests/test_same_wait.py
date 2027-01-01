"""Asking for a new password says nothing about who has an account."""

import time

from django.contrib.auth import get_user_model
from django.core import mail

from accounts.tests.test_emails import EMAIL, ask
from accounts.tests.test_sign_in import PASSWORD, Browser, browser, signed_up  # noqa: F401
from config.middleware import SAME_WAIT


def test_nobody_can_tell_whether_an_address_has_an_account(signed_up):  # noqa: F811
    get_user_model().objects.create_user("closed", "closed@example.com", PASSWORD, is_active=False)
    mail.outbox.clear()
    answers = []
    for email in (EMAIL, "nobody@example.com", "closed@example.com"):
        start = time.monotonic()
        answer = ask(Browser(), email)
        answers.append((answer.status_code, answer.content))
        assert SAME_WAIT <= time.monotonic() - start < SAME_WAIT + 0.4

    assert len(set(answers)) == 1
    assert [each.to for each in mail.outbox] == [[EMAIL]]
