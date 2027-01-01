"""The emails about an account, and the links in them."""

import smtplib
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.mail.backends.locmem import EmailBackend
from django.utils import timezone

from accounts import services
from accounts.tests.test_sign_in import (  # noqa: F401
    ACCOUNT, ALLAUTH, PASSWORD, Browser, browser, confirm_last, link, signed_up, unconfirmed,
)  # fmt: skip

EMAIL, NEW = "danny@example.com", "another-long-password"
PI = "the-pi.example.ts.net"  # the address that the API sees, which no email may show


def confirm(browser, key):  # noqa: F811
    return browser.send("POST", "/email/verify", {"key": key})


def ask(browser, email=EMAIL):  # noqa: F811
    return browser.send("POST", "/password/request", {"email": email})


def reset(browser, key, password=NEW):  # noqa: F811
    return browser.send("POST", "/password/reset", {"key": key, "password": password})


def sign_in(password, browser=None):  # noqa: F811
    return (browser or Browser()).send("POST", "/login", {"username": "DannyS", "password": password}).status_code


def must_confirm(answer):
    """What the web app looks at to say that they have to confirm their address first."""
    flows = answer.json()["data"]["flows"]
    return answer.status_code == 401 and {"id": "verify_email", "is_pending": True} in flows


def test_the_link_in_the_first_email_confirms_the_address_once(unconfirmed):  # noqa: F811
    key, stranger = link("verify-email"), Browser()

    shown = stranger.get(f"{ALLAUTH}/auth/email/verify", headers={"X-Email-Verification-Key": key})
    assert shown.json()["data"]["email"] == EMAIL
    assert not EmailAddress.objects.get().verified  # looking at the page isn't enough

    assert confirm(stranger, key).status_code == 401  # confirmed, but it signs nobody in on another device
    assert not stranger.is_signed_in()
    assert EmailAddress.objects.get().verified
    assert confirm(stranger, key).status_code == 400
    assert sign_in(PASSWORD) == 200


def test_nobody_signs_in_before_they_confirm_and_signing_in_sends_another_link(unconfirmed):  # noqa: F811
    names = [{"username": "DannyS"}, {"email": EMAIL}]
    for name in names:
        other = Browser()
        assert must_confirm(other.send("POST", "/login", {**name, "password": PASSWORD}))
        assert not other.is_signed_in()
        assert other.get("/api/inventory").status_code == 401
    assert len(mail.outbox) == 1  # not at once

    cache.clear()
    assert must_confirm(other.send("POST", "/login", {"username": "DannyS", "password": PASSWORD}))
    assert [each.to for each in mail.outbox] == [[EMAIL], [EMAIL]]
    assert confirm_last(other).status_code == 200
    assert other.is_signed_in()


def test_a_wrong_password_sends_no_link(unconfirmed):  # noqa: F811
    cache.clear()
    assert sign_in("not-the-password") == 400
    assert len(mail.outbox) == 1


def test_an_admin_made_on_the_command_line_confirms_their_address_too(browser):  # noqa: F811
    admin = get_user_model().objects.create_superuser("DannyS", EMAIL, PASSWORD)
    assert sign_in(PASSWORD, browser) == 401

    assert confirm_last(browser).status_code == 200

    address = EmailAddress.objects.get(user=admin)
    admin.refresh_from_db()
    assert (address.email, address.verified, address.primary, admin.email) == (EMAIL, True, True, EMAIL)
    assert browser.is_signed_in()


def test_signing_up_with_a_taken_address_looks_the_same_and_tells_its_owner(signed_up):  # noqa: F811
    cache.clear()
    new, taken = (
        Browser().send("POST", "/signup", {**ACCOUNT, "username": name, "email": email})
        for name, email in (("someone", "someone@example.com"), ("another", EMAIL))
    )

    assert must_confirm(new) and must_confirm(taken)
    assert new.content == taken.content
    assert get_user_model().objects.count() == 2
    assert mail.outbox[-1].to == [EMAIL]
    assert mail.outbox[-1].subject == "Soft Corners: you already have an account"
    assert "http://localhost:5173/reset-password\n" in mail.outbox[-1].body


def test_a_forgotten_password_can_be_replaced_once(signed_up):  # noqa: F811
    assert ask(Browser(), "Danny@Example.com").status_code == 200
    key, other = link("reset-password"), Browser()
    assert "DannyS" in mail.outbox[-1].body
    assert reset(other, key, "12345678").status_code == 400

    assert reset(other, key).status_code == 401  # changed, but it signs nobody in

    assert not signed_up.is_signed_in()
    assert [sign_in(PASSWORD), sign_in(NEW)] == [400, 200]
    assert mail.outbox[-1].subject == "Soft Corners: your password was changed"
    assert reset(other, key, "yet-another-password").status_code == 400


def test_a_link_to_a_new_password_works_for_a_day(signed_up, settings, monkeypatch):  # noqa: F811
    ask(signed_up)
    key = link("reset-password")
    monkeypatch.setattr("django.contrib.auth.tokens.PasswordResetTokenGenerator._now",
                        lambda self: timezone.make_naive(timezone.now()) + timezone.timedelta(days=1, minutes=1))  # fmt: skip

    assert reset(Browser(), key).status_code == 400
    assert get_user_model().objects.get().check_password(PASSWORD)


def test_emails_show_neither_the_api_nor_where_someone_is(signed_up, settings):  # noqa: F811
    settings.ALLOWED_HOSTS = [PI]
    settings.DEFAULT_FROM_EMAIL = "Soft Corners <help@example.com>"
    settings.ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-Real-IP"
    get_user_model().objects.create_user("other", "other@example.com")
    cache.clear()
    signed_up.defaults |= {"HTTP_HOST": PI, "HTTP_X_REAL_IP": "203.0.113.1", "HTTP_USER_AGENT": "TestBrowser/1"}
    mail.outbox.clear()

    ask(signed_up)
    for email in ("other@example.com", "new@example.com"):
        body = {"email": email, "password": PASSWORD}
        assert signed_up.send("POST", "/new-email", body, under="/api/account").status_code == 204
    body = {"key": link("change-email")}
    assert signed_up.send("POST", "/change-email", body, under="/api/account").status_code == 204
    assert signed_up.change_password(PASSWORD, NEW).status_code == 200
    signed_up.send("DELETE", "/session")
    cache.clear()
    for name, email in (("someone", "someone@example.com"), ("another", "new@example.com")):
        signed_up.send("POST", "/signup", {**ACCOUNT, "username": name, "email": email})

    assert [each.subject for each in mail.outbox] == [
        "Soft Corners: choose a new password",
        "Soft Corners: this address is already in use",
        "Soft Corners: confirm your new email address",
        "Soft Corners: your email address was changed",
        "Soft Corners: your password was changed",
        "Soft Corners: confirm your email address",
        "Soft Corners: you already have an account",
    ]
    for each in mail.outbox:
        text = each.message().as_string() + each.body
        assert not any(secret in text for secret in (PI, "203.0.113.1", "TestBrowser", "&#", "{"))
        assert each.from_email == "Soft Corners <help@example.com>"
        assert each.body.endswith("Soft Corners\nhttp://localhost:5173")
    assert "http://localhost:5173/reset-password\n" in mail.outbox[4].body


def test_signing_up_works_while_the_email_service_does_not(browser, monkeypatch, caplog):  # noqa: F811
    def fail(self, messages):
        raise smtplib.SMTPRecipientsRefused({EMAIL: (550, b"no such address")})

    monkeypatch.setattr(EmailBackend, "send_messages", fail)
    body = {"username": "DannyS", "email": EMAIL, "password": PASSWORD}

    assert must_confirm(browser.send("POST", "/signup", body))
    assert get_user_model().objects.get().username == "DannyS"
    assert "An email was not sent: SMTPRecipientsRefused" in caplog.text
    assert "example.com" not in caplog.text


def test_nobody_waits_for_the_email_service(signed_up, monkeypatch):  # noqa: F811
    answered, sent = Event(), []
    monkeypatch.setattr("accounts.services._sender", ThreadPoolExecutor(1))
    monkeypatch.setattr(EmailBackend, "send_messages", lambda self, messages: sent.append(answered.wait(5)))

    assert ask(signed_up).status_code == 200
    answered.set()

    services._sender.shutdown()
    assert sent == [True]
