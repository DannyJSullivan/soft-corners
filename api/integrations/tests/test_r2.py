import pytest
from botocore.stub import Stubber

from integrations.file_storage.r2 import Bucket, StorageError

SETTINGS = {
    "endpoint": "https://account.r2.example",
    "name": "backups",
    "key_id": "the-key-id",
    "secret": "the-secret",
}


@pytest.fixture
def bucket():
    return Bucket(**SETTINGS)


@pytest.fixture
def r2(bucket):
    """Answers only the exact calls a test expects, and sends nothing."""
    with Stubber(bucket._client) as stub:
        yield stub
        stub.assert_no_pending_responses()


def test_every_page_of_names_is_read(bucket, r2):
    first = {"Contents": [{"Key": "a"}, {"Key": "b"}], "IsTruncated": True, "NextContinuationToken": "more"}
    r2.add_response("list_objects_v2", first, {"Bucket": "backups"})
    r2.add_response(
        "list_objects_v2", {"Contents": [{"Key": "c"}]}, {"Bucket": "backups", "ContinuationToken": "more"}
    )

    assert bucket.file_names() == {"a", "b", "c"}


def test_an_empty_bucket_has_no_names(bucket, r2):
    r2.add_response("list_objects_v2", {"KeyCount": 0}, {"Bucket": "backups"})

    assert bucket.file_names() == set()


def test_a_file_keeps_its_name_and_contents(bucket, tmp_path, monkeypatch):
    file = tmp_path / "one.dump.age"
    file.write_bytes(b"encrypted")
    sent = []
    monkeypatch.setattr(
        bucket._client, "put_object", lambda Bucket, Key, Body: sent.append((Bucket, Key, Body.read()))
    )

    bucket.save(file)

    assert sent == [("backups", "one.dump.age", b"encrypted")]


def test_a_refusal_says_why_without_the_secret(bucket, r2, tmp_path):
    file = tmp_path / "one.dump.age"
    file.touch()
    r2.add_client_error("list_objects_v2", "AccessDenied", "Access Denied", 403)
    r2.add_client_error("put_object", "ObjectLockedByBucketPolicy", "The object is locked", 409)

    with pytest.raises(StorageError, match="AccessDenied") as listing:
        bucket.file_names()
    with pytest.raises(StorageError, match=r"one\.dump\.age.*locked") as saving:
        bucket.save(file)

    for error in (listing, saving):
        assert SETTINGS["secret"] not in str(error.value)


@pytest.mark.parametrize("missing", SETTINGS)
def test_every_setting_is_needed(missing):
    with pytest.raises(StorageError, match="needs"):
        Bucket(**{**SETTINGS, missing: ""})


def test_an_endpoint_that_is_no_address_is_refused():
    with pytest.raises(StorageError, match="Invalid endpoint"):
        Bucket(**{**SETTINGS, "endpoint": "account.r2.example"})
