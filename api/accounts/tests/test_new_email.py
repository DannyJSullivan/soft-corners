"""Changing an email address. The new one counts for nothing until its link is opened."""

from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.utils import timezone

from accounts.tests.test_emails import EMAIL, ask, sign_in
from accounts.tests.test_sign_in import (  # noqa: F401
    ACCOUNT, ALLAUTH, PASSWORD, Browser, browser, confirm_last, link, signed_up, unconfirmed,
)  # fmt: skip

NEW = "new@example.com"


def want(browser, email=NEW, password=PASSWORD):  # noqa: F811
    return browser.send("POST", "/new-email", {"email": email, "password": password}, under="/api/account")


def check(browser, key):  # noqa: F811
    return browser.send("POST", "/change-email/check", {"key": key}, under="/api/account")


def change(browser, key):  # noqa: F811
    return browser.send("POST", "/change-email", {"key": key}, under="/api/account")


def saved():
    """Every address in the database, and whether it is confirmed."""
    user = get_user_model().objects.get(username="DannyS")
    return user.email, list(EmailAddress.objects.filter(user=user).values_list("email", "verified", "primary"))


def test_an_address_changes_only_when_its_link_is_used(signed_up):  # noqa: F811
    assert want(signed_up, " New@Example.com ").status_code == 204
    key = link("change-email")
    assert mail.outbox[-1].to == [NEW] and "DannyS" in mail.outbox[-1].body

    assert check(signed_up, key).json() == {"email": NEW}
    assert saved() == (EMAIL, [(EMAIL, True, True)])

    sent = len(mail.outbox)
    assert change(signed_up, key).status_code == 204
    assert saved() == (NEW, [(NEW, True, True)])
    assert signed_up.is_signed_in()

    assert [each.to for each in mail.outbox[sent:]] == [[EMAIL]]
    assert mail.outbox[-1].subject == "Soft Corners: your email address was changed"
    assert NEW not in mail.outbox[-1].body
    answers = [
        Browser().send("POST", "/login", {"email": email, "password": PASSWORD}).status_code for email in (EMAIL, NEW)
    ]
    assert answers == [400, 200]
    assert change(signed_up, key).status_code == 404  # once


def test_until_then_the_new_address_is_good_for_nothing(signed_up):  # noqa: F811
    want(signed_up)
    sent = len(mail.outbox)

    assert Browser().send("POST", "/login", {"email": NEW, "password": PASSWORD}).status_code == 400
    ask(Browser(), NEW)
    assert len(mail.outbox) == sent
    # Its real owner can still sign up.
    cache.clear()
    Browser().send("POST", "/signup", {**ACCOUNT, "username": "owner", "email": NEW})
    assert get_user_model().objects.filter(email=NEW).exists()


def test_a_link_works_only_for_the_account_that_asked(signed_up):  # noqa: F811
    want(signed_up)
    key = link("change-email")
    get_user_model().objects.create_user("other", "other@example.com", PASSWORD)
    call_command("set_email", "other", "other@example.com")
    other, nobody = Browser(), Browser()
    other.send("POST", "/login", {"username": "other", "password": PASSWORD})
    assert other.is_signed_in()

    assert [check(other, key).status_code, change(other, key).status_code] == [404, 404]
    assert [check(nobody, key).status_code, change(nobody, key).status_code] == [401, 401]
    assert saved() == (EMAIL, [(EMAIL, True, True)])


def test_a_new_password_or_another_new_address_ends_older_links(signed_up):  # noqa: F811
    want(signed_up)
    before = link("change-email")
    signed_up.change_password(PASSWORD, "another-long-password")
    assert change(signed_up, before).status_code == 404

    want(signed_up, "one@example.com", "another-long-password")
    one = link("change-email")
    want(signed_up, "two@example.com", "another-long-password")
    assert change(signed_up, link("change-email")).status_code == 204
    assert change(signed_up, one).status_code == 404
    assert saved()[0] == "two@example.com"


def test_a_link_works_for_three_days(signed_up, monkeypatch):  # noqa: F811
    want(signed_up)
    key, now = link("change-email"), timezone.now().timestamp()
    day = timedelta(days=1).total_seconds()

    monkeypatch.setattr("django.core.signing.time.time", lambda: now + 3 * day - 60)
    assert check(signed_up, key).status_code == 200
    monkeypatch.setattr("django.core.signing.time.time", lambda: now + 3 * day + 60)
    assert check(signed_up, key).status_code == 404


@pytest.mark.parametrize(
    ("email", "password", "why"),
    [
        (NEW, "wrong", "password"),
        (NEW, "", "password"),
        ("not an address", PASSWORD, "valid email"),
        ("", PASSWORD, "valid email"),
        (f"{'x' * 250}@example.com", PASSWORD, "valid email"),
        ("DANNY@example.com", PASSWORD, "already your"),
    ],
)
def test_what_cannot_be_asked_for_says_why_and_sends_nothing(signed_up, email, password, why):  # noqa: F811
    sent = len(mail.outbox)
    answer = want(signed_up, email, password)

    assert answer.status_code == 409 and why in answer.json()["detail"]
    assert len(mail.outbox) == sent


def test_passwords_and_emails_are_limited(signed_up):  # noqa: F811
    assert want(signed_up, password="wrong").status_code == 409
    assert want(signed_up).status_code == 204  # a wrong password doesn't count as an email
    again = want(signed_up)
    assert again.status_code == 409 and "a moment ago" in again.json()["detail"]

    answers = [want(signed_up, password="wrong").json()["detail"] for _ in range(8)]
    assert answers[-1] == "Too many tries. Wait a minute."


def test_a_taken_address_gets_an_email_and_the_page_does_not_tell(signed_up):  # noqa: F811
    get_user_model().objects.create_user("other", "other@example.com")
    free, taken = want(signed_up), want(signed_up, "other@example.com")

    assert (free.status_code, free.content) == (taken.status_code, taken.content)
    assert mail.outbox[-1].to == ["other@example.com"]
    assert mail.outbox[-1].subject == "Soft Corners: this address is already in use"
    assert "change-email" not in mail.outbox[-1].body and "DannyS" not in mail.outbox[-1].body


def test_an_address_that_someone_took_since_is_refused(signed_up):  # noqa: F811
    want(signed_up)
    get_user_model().objects.create_user("other", NEW)

    assert change(signed_up, link("change-email")).status_code == 404
    assert saved() == (EMAIL, [(EMAIL, True, True)])


def test_allauths_own_way_to_change_addresses_is_closed(signed_up):  # noqa: F811
    def send(method, body):
        return signed_up.send(method, "/email", body, under=f"{ALLAUTH}/account").status_code

    reauthenticate = signed_up.send("POST", "/reauthenticate", {"password": PASSWORD})

    assert reauthenticate.status_code == 403
    assert [send("POST", {"email": NEW}), send("DELETE", {"email": EMAIL})] == [401, 401]
    assert send("PATCH", {"email": EMAIL, "primary": True}) == 401
    assert saved() == (EMAIL, [(EMAIL, True, True)])


def test_an_admin_can_let_someone_in(unconfirmed, capsys):  # noqa: F811
    sent = len(mail.outbox)
    assert sign_in(PASSWORD) == 401

    call_command("set_email", "dannys", EMAIL)
    assert sign_in(PASSWORD) == 200
    call_command("set_email", EMAIL, "New@example.com")
    assert saved() == (NEW, [(NEW, True, True)])
    assert NEW in capsys.readouterr().out
    assert len(mail.outbox) == sent

    get_user_model().objects.create_user("other", "other@example.com")
    for name, email, why in [
        ("DannyS", "other@example.com", "Another account"),
        ("DannyS", "nothing", "valid email"),
        ("nobody", NEW, "Nobody has"),
    ]:
        with pytest.raises(CommandError, match=why):
            call_command("set_email", name, email)


def test_the_admin_site_needs_no_confirmed_address(unconfirmed, admin_site, client):  # noqa: F811
    get_user_model().objects.update(role="admin")

    answer = client.post("/login/?next=/", {"username": "DannyS", "password": PASSWORD})

    assert answer.status_code == 302
    assert client.get("/").status_code == 200
