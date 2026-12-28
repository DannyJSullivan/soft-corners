import pytest
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.http import HttpResponse

from config.middleware import private_unless_public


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
