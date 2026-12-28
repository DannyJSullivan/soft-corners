import pytest
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.core.exceptions import MiddlewareNotUsed
from django.http import HttpResponse

from config.middleware import only_from_vercel, private_unless_public


@pytest.mark.parametrize(
    ("headers", "status"),
    [({}, 403), ({"X-Api-Secret": ""}, 403), ({"X-Api-Secret": "wrong"}, 403), ({"X-Api-Secret": "right"}, 200)],
)
def test_only_a_request_with_the_secret_gets_in(rf, settings, headers, status):
    settings.API_SECRET = "right"

    response = only_from_vercel(lambda request: HttpResponse())(rf.get("/", headers=headers))

    assert response.status_code == status


def test_the_secret_is_checked_before_anything_else(settings):
    assert settings.MIDDLEWARE[0] == "config.middleware.only_from_vercel"


def test_the_check_is_off_without_a_secret(settings):
    settings.API_SECRET = ""

    with pytest.raises(MiddlewareNotUsed):
        only_from_vercel(None)


@pytest.mark.parametrize(
    ("page_asks_for", "reads_session", "sent"),
    [
        (None, False, "private, no-store"),
        (None, True, "private, no-store"),
        ("public, max-age=60", False, "public, max-age=60"),
        ("public, max-age=60", True, "private, no-store"),
    ],
)
def test_only_a_page_that_ignores_the_session_can_be_public(rf, page_asks_for, reads_session, sent):
    def page(request):
        if reads_session:
            request.session.get("anything")
        return HttpResponse(headers={"Cache-Control": page_asks_for} if page_asks_for else {})

    request = rf.get("/")
    request.session = SessionStore()

    assert private_unless_public(page)(request)["Cache-Control"] == sent
