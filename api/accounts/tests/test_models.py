import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from accounts.models import Role
from conftest import refused_by

User = get_user_model()


def test_names_and_emails_are_unique_whatever_the_capitals(user):
    with refused_by("app_user_username_any_case"):
        User.objects.create_user("Collector", "new@example.com")
    with refused_by("app_user_email_key"):
        User.objects.create_user("new", "Collector@Example.com")
    with refused_by("app_user_email_lowercase"):
        User.objects.create(username="new", email="New@example.com")


@pytest.mark.django_db
def test_a_username_cannot_look_like_an_email():
    with refused_by("app_user_username_check"):
        User.objects.create_user("someone@example.com", "new@example.com")


def test_a_role_must_be_known(user):
    with refused_by("app_user_role_check"):
        User.objects.filter(pk=user.pk).update(role="owner")


def test_only_an_active_admin_may_use_the_admin_site(user, monkeypatch):
    assert not user.is_staff
    assert not user.has_perm("catalog.change_card")

    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "long-enough-for-a-test")
    call_command("createsuperuser", username="boss", email="boss@example.com", interactive=False, verbosity=0)
    admin = User.objects.get(username="boss")
    assert admin.role == Role.ADMIN
    assert admin.is_staff
    assert admin.has_perm("catalog.change_card")

    admin.is_active = False
    assert not admin.is_staff
    assert not admin.has_perm("catalog.change_card")
