import pytest
from django.apps import apps

from accounts.models import User


@pytest.fixture
def tables():
    """Every table that points at a user, also through another table, and the users themselves."""
    owned, found = {User}, True
    while found:
        found = {
            model
            for model in apps.get_models()
            for field in model._meta.concrete_fields
            if field.is_relation and field.related_model in owned and model not in owned
        }
        owned |= found
    return owned
