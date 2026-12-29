import pytest
from allauth.account.models import EmailAddress

from accounts.services import save_preference

SESSION = "/api/auth/browser/v1/auth/session"


@pytest.fixture
def signed_in(client, user):
    EmailAddress.objects.create(user=user, email=user.email, primary=True)
    client.force_login(user)
    return client


def test_the_theme_is_saved_and_comes_with_the_session(signed_in, user):
    assert "theme" not in signed_in.get(SESSION).json()["data"]["user"]

    for theme in ("light", "device", "dark"):
        response = signed_in.put("/api/account/theme", {"theme": theme}, content_type="application/json")
        assert response.status_code == 204
        assert signed_in.get(SESSION).json()["data"]["user"]["theme"] == theme


def test_grading_fees_count_until_the_user_says_no(signed_in, user):
    assert signed_in.get(SESSION).json()["data"]["user"]["count_grading_fees"] is True

    for count in (False, True):
        response = signed_in.put("/api/account/grading-fees", {"count": count}, content_type="application/json")
        assert response.status_code == 204
        assert signed_in.get(SESSION).json()["data"]["user"]["count_grading_fees"] is count


def test_saving_one_preference_keeps_the_others(user):
    save_preference(user, "theme", "light")
    save_preference(user, "desktop_columns", ["sku"])
    user.preferences = {}  # another window, which hasn't seen those two
    save_preference(user, "theme", "dark")

    user.refresh_from_db()
    assert user.preferences == {"theme": "dark", "desktop_columns": ["sku"]}
