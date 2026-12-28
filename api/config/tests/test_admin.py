"""The admin site, with the settings its own container uses."""

import importlib

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from config import settings as api_settings

# Only the image has the collected styles.
pytestmark = pytest.mark.filterwarnings("ignore:No directory at")

ORIGIN = "https://admin.example"
PASSWORD = "a-long-test-password"


@pytest.fixture
def admin_site(settings, monkeypatch):
    monkeypatch.setenv("ADMIN_ORIGIN", ORIGIN)
    admin_settings = importlib.import_module("config.admin_settings")
    for name, value in vars(admin_settings).items():
        if name.isupper() and value != getattr(api_settings, name, None):
            setattr(settings, name, value)


def sign_in(role, origin=ORIGIN):
    get_user_model().objects.create_user("someone", "someone@example.com", PASSWORD, role=role)
    browser = Client(enforce_csrf_checks=True)
    browser.get("/login/")
    token = browser.cookies["soft_corners_admin_csrf"].value
    form = {"username": "someone", "password": PASSWORD, "csrfmiddlewaretoken": token}
    browser.post("/login/", form, headers={"Origin": origin})
    return browser


@pytest.mark.parametrize("path", ["/", "/login/", "/admin/", "/api/admin/"])
def test_the_public_api_has_no_admin(client, path):
    assert client.get(path).status_code == 404


def test_the_admin_site_has_no_api(admin_site, client):
    # The admin sends an unknown address to its sign-in page.
    assert client.get("/api/hello").headers["Location"].startswith("/login/")


def test_the_sign_in_page_answers_without_a_query(admin_site, client):
    # The health check opens it. Without the django_db mark, a query fails the test.
    assert client.get("/login/").status_code == 200


@pytest.mark.django_db
def test_an_admin_can_sign_in(admin_site):
    browser = sign_in("admin")

    assert browser.get("/").status_code == 200
    assert "sessionid" not in browser.cookies


@pytest.mark.django_db
def test_a_member_cannot_sign_in(admin_site):
    assert sign_in("member").get("/").status_code == 302


@pytest.mark.django_db
def test_another_site_cannot_send_the_sign_in_form(admin_site):
    assert sign_in("admin", origin="https://evil.example").get("/").status_code == 302
