"""The limits that allauth doesn't have by itself, and where they are counted."""

from datetime import timedelta

import pytest
from allauth.account import app_settings
from allauth.core.internal.ratelimit import parse_rates
from allauth.core.ratelimit import consume
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.utils import timezone

from accounts.services import EVERYONE
from accounts.tests.test_emails import EMAIL, ask, sign_in
from accounts.tests.test_new_email import want
from accounts.tests.test_sign_in import ACCOUNT, PASSWORD, Browser, browser, signed_up, unconfirmed  # noqa: F401


@pytest.fixture
def later(monkeypatch):
    """Moves the clock that the limits look at."""
    clock = {"now": timezone.now().timestamp()}
    monkeypatch.setattr("allauth.core.internal.ratelimit.time.time", lambda: clock["now"])

    def later(**time):
        clock["now"] += timedelta(**time).total_seconds()

    return later


@pytest.fixture
def from_address(settings):
    """A browser at an IP address of its own."""
    settings.ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-Real-IP"

    def from_address(ip):
        visitor = Browser()
        visitor.defaults["HTTP_X_REAL_IP"] = ip
        return visitor

    return from_address


def sign_up(visitor, number, **change):
    body = {"username": f"person{number}", "email": f"person{number}@example.com", "password": PASSWORD, **change}
    return visitor.send("POST", "/signup", body)


def test_one_visitor_can_make_10_accounts_a_day(browser, from_address, later):  # noqa: F811
    visitor = from_address("203.0.113.1")
    for number in range(3):  # a mistake is no account
        assert sign_up(visitor, number, password="short").status_code == 400
    assert {sign_up(visitor, number).status_code for number in range(10)} == {401}

    refused = sign_up(visitor, 10)
    assert (refused.status_code, refused["Retry-After"]) == (429, "86400")
    assert sign_up(visitor, 11, email="person0@example.com").status_code == 429  # a taken address is no different
    assert get_user_model().objects.count() == len(mail.outbox) == 10
    assert sign_up(from_address("203.0.113.2"), 12).status_code == 401
    later(days=1, seconds=1)
    assert sign_up(visitor, 13).status_code == 401


def test_signing_in_does_not_count_as_a_new_account(unconfirmed, settings):  # noqa: F811
    settings.ACCOUNT_RATE_LIMITS = {**settings.ACCOUNT_RATE_LIMITS, "new_account": "2/d/ip"}
    for _ in range(3):
        assert sign_in(PASSWORD) == 401
    assert sign_up(Browser(), 1).status_code == 401


def test_the_whole_site_has_a_limit_for_new_accounts(browser, from_address):  # noqa: F811
    statuses = [sign_up(from_address(f"203.0.113.{number}"), number).status_code for number in range(51)]

    assert statuses == [401] * 50 + [429]


def test_one_address_gets_few_emails(signed_up, later):  # noqa: F811
    sent = len(mail.outbox)
    statuses = []
    for _ in range(7):
        statuses += [ask(Browser()).status_code, ask(Browser()).status_code]
        later(minutes=20)  # so that the limit for one IP address isn't reached first

    assert statuses == [200, 429] * 5 + [429] * 4
    assert len(mail.outbox) == sent + 5
    # An address without an account gets the same answers.
    assert [ask(Browser(), "nobody@example.com").status_code for _ in range(2)] == [200, 429]


def test_signing_in_sends_at_most_5_links_a_day(unconfirmed, later):  # noqa: F811
    for _ in range(8):
        later(minutes=6)
        assert sign_in(PASSWORD) == 401

    assert [each.to for each in mail.outbox] == [[EMAIL]] * 5


def test_one_account_can_ask_for_5_new_addresses_a_day(signed_up, later):  # noqa: F811
    sent = len(mail.outbox)
    answers = [want(signed_up, f"stranger{number}@example.com") for number in range(6)]

    assert [each.status_code for each in answers] == [204] * 5 + [409]
    assert answers[5].json()["detail"] == "You can ask for 5 links a day. Try again tomorrow."
    assert len(mail.outbox) == sent + 5


def test_confirmations_leave_room_for_new_passwords(signed_up, settings, caplog):  # noqa: F811
    settings.ACCOUNT_RATE_LIMITS = {**settings.ACCOUNT_RATE_LIMITS, "confirmations": "1/d/key"}
    assert want(signed_up, "one@example.com").status_code == 204
    sent = len(mail.outbox)

    assert want(signed_up, "two@example.com").status_code == 204
    assert sign_up(Browser(), 1).status_code == 429  # it could never be confirmed
    assert len(mail.outbox) == sent and "limit" in caplog.text and "@" not in caplog.text
    assert ask(Browser()).status_code == 200
    signed_up.change_password(PASSWORD, "another-long-password")
    assert [each.subject for each in mail.outbox[sent:]] == [
        "Soft Corners: choose a new password", "Soft Corners: your password was changed",
    ]  # fmt: skip


def test_wrong_passwords_of_one_visitor_are_limited_for_a_day(signed_up, from_address, later):  # noqa: F811
    visitor = from_address("203.0.113.1")

    def wrong(number):
        body = {"username": f"nobody{number}", "password": "a-wrong-password"}
        later(seconds=7)
        return visitor.send("POST", "/login", body).json()["errors"][0]["code"]

    assert [wrong(number) for number in range(101)][-2:] == ["username_password_mismatch", "too_many_login_attempts"]
    body = {"username": ACCOUNT["username"], "password": PASSWORD}
    assert from_address("203.0.113.2").send("POST", "/login", body).status_code == 200


def test_no_try_is_counted_for_more_than_a_day():
    """As the privacy policy says. These are allauth's own limits with ours."""
    rates = [rate for rates in app_settings.RATE_LIMITS.values() for rate in parse_rates(rates)]

    assert max(rate.duration for rate in rates) == timedelta(days=1).total_seconds()


def test_many_other_counts_do_not_push_one_out(rf):
    cache.clear()
    request = rf.post("/")
    assert consume(request, action="confirm_email", key=EMAIL)
    for number in range(1000):
        consume(request, action="confirm_email", key=f"{number}@example.com")

    assert not consume(request, action="confirm_email", key=EMAIL)
    assert consume(request, action="new_account", key=EVERYONE)
