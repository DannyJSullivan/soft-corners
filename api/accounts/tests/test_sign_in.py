"""Sign-up, sign-in, sign-out and a new password, through the addresses the web app calls."""

import json
import re

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client

ALLAUTH = "/api/auth/browser/v1"
AUTH = f"{ALLAUTH}/auth"
PASSWORD = "a-long-test-password"
ACCOUNT = {"username": "DannyS", "email": "Danny@Example.com", "password": PASSWORD}


class Browser(Client):
    """Sends the CSRF token the way the web app does."""

    def __init__(self):
        super().__init__(enforce_csrf_checks=True)
        self.get(f"{AUTH}/session")

    def send(self, method, path, body=None, under=AUTH):
        return self.generic(
            method,
            under + path,
            "" if body is None else json.dumps(body),
            content_type="application/json",
            headers={"X-CSRFToken": self.cookies["csrftoken"].value, "Origin": "http://localhost:5173"},
        )

    def change_password(self, current, new):
        body = {"current_password": current, "new_password": new}
        return self.send("POST", "/password/change", body, under=f"{ALLAUTH}/account")

    def is_signed_in(self):
        return self.get(f"{AUTH}/session").status_code == 200


def link(page):
    """The key in the last email's link."""
    return re.search(rf"^http://localhost:5173/{page}/(\S+)$", mail.outbox[-1].body, re.MULTILINE)[1].replace("%3A", ":")


def confirm_last(browser):
    return browser.send("POST", "/email/verify", {"key": link("verify-email")})


@pytest.fixture
def browser(db, settings):
    settings.ACCOUNT_SIGNUP_ENABLED = True
    cache.clear()  # allauth counts attempts there
    return Browser()


@pytest.fixture
def unconfirmed(browser):
    """Signed up, and hasn't opened the link yet."""
    response = browser.send("POST", "/signup", ACCOUNT)
    assert response.status_code == 401, response.content
    return browser


@pytest.fixture
def signed_up(unconfirmed):
    assert confirm_last(unconfirmed).status_code == 200
    return unconfirmed


def test_signing_up_and_confirming_signs_you_in(signed_up):
    session = signed_up.get(f"{AUTH}/session").json()

    assert session["data"]["user"]["username"] == "DannyS"
    assert session["data"]["user"]["email"] == "danny@example.com"
    assert get_user_model().objects.get().role == "member"
    assert "http://localhost:5173/verify-email/" in mail.outbox[0].body


@pytest.mark.parametrize(
    "name",
    [{"username": "DannyS"}, {"username": "dannys"}, {"email": "danny@example.com"}, {"email": "DANNY@example.com"}],
)
def test_you_can_sign_out_and_back_in_with_either_name(signed_up, name):
    signed_up.send("DELETE", "/session")
    assert not signed_up.is_signed_in()

    response = signed_up.send("POST", "/login", {**name, "password": PASSWORD})

    assert response.status_code == 200
    assert signed_up.is_signed_in()


def test_a_wrong_password_is_refused(signed_up):
    browser = Browser()

    response = browser.send("POST", "/login", {"username": "DannyS", "password": "not-the-password"})

    assert response.status_code == 400
    assert not browser.is_signed_in()


def test_a_closed_account_cannot_sign_in(signed_up):
    get_user_model().objects.update(is_active=False)

    right, wrong = (
        Browser().send("POST", "/login", {"username": "DannyS", "password": password})
        for password in (PASSWORD, "not-the-password")
    )

    assert not signed_up.is_signed_in()
    # The web app says that the account is closed when nothing is pending. Only the right password gets that.
    assert right.status_code == 401
    assert not any(flow.get("is_pending") for flow in right.json()["data"]["flows"])
    assert wrong.status_code == 400


def test_a_new_password_signs_out_every_other_browser(signed_up):
    new = "another-long-password"
    other = Browser()
    assert other.send("POST", "/login", {"username": "DannyS", "password": PASSWORD}).status_code == 200

    response = signed_up.change_password(PASSWORD, new)

    assert response.status_code == 200, response.content
    assert response["Cache-Control"] == "private, no-store"
    assert signed_up.is_signed_in() and not other.is_signed_in()
    answers = [other.send("POST", "/login", {"username": "DannyS", "password": each}) for each in (PASSWORD, new)]
    assert [answer.status_code for answer in answers] == [400, 200]


@pytest.mark.parametrize(
    ("current", "new", "field"),
    [
        ("not-the-password", "another-long-password", "current_password"),
        ("", "another-long-password", "current_password"),
        (PASSWORD, "12345678", "new_password"),
        (PASSWORD, "danny@example.com", "new_password"),
    ],
)
def test_a_password_that_cannot_be_changed_says_which_field_is_wrong(signed_up, current, new, field):
    response = signed_up.change_password(current, new)

    assert response.status_code == 400
    assert {error["param"] for error in response.json()["errors"]} == {field}
    assert get_user_model().objects.get().check_password(PASSWORD)


def test_only_someone_signed_in_can_change_a_password(browser):
    assert browser.change_password(PASSWORD, "another-long-password").status_code == 401


def test_guessing_the_password_with_an_open_browser_is_limited(signed_up):
    answers = [signed_up.change_password("wrong", "another-long-password").status_code for _ in range(6)]

    assert answers == [400] * 5 + [429]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"email": "new@example.com", "username": "dannys"}, "username"),
        ({"email": "new@example.com", "username": "someone@example.com"}, "username"),
        ({"email": "new@example.com", "username": "ab"}, "username"),
        ({"email": "new@example.com", "username": "someone-new", "password": "12345678"}, "password"),
        ({"username": "someone-new", "email": ""}, "email"),
        ({"email": "new@example.com", "username": ""}, "username"),
    ],
)
def test_a_bad_sign_up_says_which_field_is_wrong(signed_up, change, field):
    response = Browser().send("POST", "/signup", {**ACCOUNT, **change})

    assert response.status_code == 400
    assert field in {error["param"] for error in response.json()["errors"]}
    assert get_user_model().objects.count() == 1


def test_one_visitor_guessing_passwords_does_not_lock_out_another(browser, settings):
    settings.ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-Real-IP"

    def guess(ip, number):
        # A new name each time, because attempts on one name have a limit of their own.
        browser.defaults["HTTP_X_REAL_IP"] = ip
        body = {"username": f"nobody{number}", "password": "a-wrong-password"}
        return browser.send("POST", "/login", body).json()["errors"][0]["code"]

    first_visitor = [guess("203.0.113.1", number) for number in range(11)]

    assert first_visitor == ["username_password_mismatch"] * 10 + ["too_many_login_attempts"]
    assert guess("203.0.113.2", 11) == "username_password_mismatch"


def test_sign_up_can_be_closed(browser, settings):
    settings.ACCOUNT_SIGNUP_ENABLED = False

    assert browser.send("POST", "/signup", ACCOUNT).status_code == 403
    assert not get_user_model().objects.exists()


def test_another_site_cannot_send_our_forms(signed_up):
    response = signed_up.delete(f"{AUTH}/session", headers={"Origin": "https://evil.example"})

    assert response.status_code == 403
    assert signed_up.is_signed_in()


def test_signed_in_responses_are_never_cached(signed_up):
    for path in (f"{AUTH}/session", "/api/hello"):
        assert signed_up.get(path)["Cache-Control"] == "private, no-store"
