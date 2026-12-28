import pytest

from conftest import refused_by
from importing.models import Decision, ImportBatch, ImportName


@pytest.fixture
def batch(release):
    return ImportBatch.objects.create(release=release, source_text="x", sheet="x", sheet_sha256="abc")


def test_the_same_sheet_cannot_be_loaded_twice(batch, release):
    with refused_by("import_batch_key"):
        ImportBatch.objects.create(release=release, source_text="x", sheet="x", sheet_sha256="abc")


def test_a_decided_name_has_a_person_and_a_pending_one_does_not(batch, person):
    with refused_by("import_name_decided_has_person"):
        ImportName.objects.create(batch=batch, printed_name="x", decision=Decision.AUTO)
    with refused_by("import_name_decided_has_person"):
        ImportName.objects.create(batch=batch, printed_name="x", person=person)
