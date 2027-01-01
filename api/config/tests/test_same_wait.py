"""Signing up and asking for a new password say nothing about who has an account."""

import time

from django.contrib.auth import get_user_model
from django.core import mail

from accounts.tests.test_emails import EMAIL, ask
from accounts.tests.test_sign_in import ACCOUNT, PASSWORD, Browser, browser, signed_up, unconfirmed  # noqa: F401
from config.middleware import RESET_REQUEST, SAME_WAIT, SIGN_UP


def test_nobody_can_tell_whether_an_address_has_an_account(signed_up):  # noqa: F811
    get_user_model().objects.create_user("closed", "closed@example.com", PASSWORD, is_active=False)
    mail.outbox.clear()
    answers = []
    for email in (EMAIL, "nobody@example.com", "closed@example.com"):
        start = time.monotonic()
        answer = ask(Browser(), email)
        answers.append((answer.status_code, answer.content))
        assert 0 <= time.monotonic() - start - SAME_WAIT[RESET_REQUEST] < 0.4

    assert len(set(answers)) == 1
    assert [each.to for each in mail.outbox] == [[EMAIL]]


def test_signing_up_takes_as_long_with_a_taken_address(signed_up, monkeypatch):  # noqa: F811
    monkeypatch.setitem(SAME_WAIT, SIGN_UP, 1)
    for name, email in (("someone", "someone@example.com"), ("another", EMAIL)):
        start = time.monotonic()
        answer = Browser().send("POST", "/signup", {**ACCOUNT, "username": name, "email": email})
        assert answer.status_code == 401
        assert 0 <= time.monotonic() - start - 1 < 0.4

    start = time.monotonic()
    assert Browser().send("POST", "/signup", {**ACCOUNT, "username": "x"}).status_code == 400
    assert time.monotonic() - start < 0.9  # a mistake in the form is answered at once
