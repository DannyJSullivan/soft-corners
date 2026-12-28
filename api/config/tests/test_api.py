import pytest
from django.db import connection


def test_hello_answers_without_a_query(client):
    # Without the django_db mark, pytest-django fails any test that touches the database.
    response = client.get("/api/hello")

    assert response.status_code == 200
    assert response.json() == {"message": "Hello from the Soft Corners API"}


@pytest.mark.django_db
def test_database_is_postgres_18_or_later():
    connection.ensure_connection()

    assert connection.vendor == "postgresql"
    assert connection.pg_version >= 180000
