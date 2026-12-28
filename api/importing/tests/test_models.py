import pytest

from conftest import refused_by
from importing.models import BatchStatus, Decision, ImportBatch, ImportName


@pytest.fixture
def batch(db):
    return ImportBatch.objects.create(category_id=1, source_name="x", sheet="x", sheet_sha256="abc")


def test_the_same_sheet_cannot_be_loaded_twice(batch, release):
    for other_release in (None, release):
        with refused_by("import_batch_key"):
            ImportBatch.objects.create(
                category_id=1, release=other_release, source_name="y", sheet="x", sheet_sha256="abc"
            )


def test_a_published_batch_has_a_release(batch, release):
    batch.status = BatchStatus.PUBLISHED
    with refused_by("import_batch_published_has_release"):
        batch.save()

    batch.release = release
    batch.save()


def test_a_decided_name_has_a_person_and_a_pending_one_does_not(batch, person):
    with refused_by("import_name_decided_has_person"):
        ImportName.objects.create(batch=batch, printed_name="x", decision=Decision.AUTO)
    with refused_by("import_name_decided_has_person"):
        ImportName.objects.create(batch=batch, printed_name="x", person=person)
