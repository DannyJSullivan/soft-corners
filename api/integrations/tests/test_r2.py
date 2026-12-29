import io
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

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


# --- photos ----------------------------------------------------------------------------

PHOTO = "incoming/1/a.jpg"


def signed(link):
    address = urlsplit(link)
    return address.path, {name: values[0] for name, values in parse_qs(address.query).items()}


def test_an_upload_link_allows_one_jpeg_of_one_size_for_five_minutes(bucket):
    path, query = signed(bucket.upload_link(PHOTO, 1234))

    assert path == f"/backups/{PHOTO}"
    assert query["X-Amz-Expires"] == "300"
    # R2 refuses the upload when a header that was signed is different. Tried on a real bucket.
    assert query["X-Amz-SignedHeaders"] == "content-length;content-type;host"


def test_a_link_to_a_photo_stops_working_and_is_the_same_for_a_while(bucket, monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr("integrations.file_storage.r2.time.time", lambda: now)
    first = bucket.link(PHOTO)
    assert signed(first)[1]["X-Amz-Expires"] == "900"
    assert signed(first)[1]["response-cache-control"] == "private, max-age=900"

    calls = []
    monkeypatch.setattr(bucket._client, "generate_presigned_url", lambda *a, **k: calls.append(a) or "new")
    now += 299
    assert bucket.link(PHOTO) == first and not calls
    now += 1
    assert bucket.link(PHOTO) == "new"


def test_reading_a_file_and_one_that_is_not_there(bucket, r2):
    asked = {"Bucket": "backups", "Key": PHOTO}
    r2.add_response("get_object", {"ETag": '"1"', "Body": io.BytesIO(b"picture")}, asked)
    r2.add_client_error("get_object", "NoSuchKey", "Not there", 404)

    file = bucket.read(PHOTO)
    assert (file.name, file.tag, file.body) == (PHOTO, '"1"', b"picture")
    assert bucket.read(PHOTO) is None


def test_only_the_file_that_was_read_is_moved(bucket, r2):
    r2.add_response("get_object", {"ETag": '"1"', "Body": io.BytesIO(b"picture")})
    file = bucket.read(PHOTO)
    copied = {
        "Bucket": "backups", "Key": "photos/1/a.jpg",
        "CopySource": {"Bucket": "backups", "Key": PHOTO}, "CopySourceIfMatch": '"1"',
    }  # fmt: skip
    r2.add_response("copy_object", {}, copied)
    r2.add_response("delete_object", {}, {"Bucket": "backups", "Key": PHOTO})
    r2.add_client_error("copy_object", "PreconditionFailed", "It changed", 412)

    bucket.move(file, "photos/1/a.jpg")
    with pytest.raises(StorageError, match="It changed"):
        bucket.move(file, "photos/1/a.jpg")


def test_deleting_says_so_when_a_file_is_still_there(bucket, r2):
    r2.add_response("delete_objects", {})
    r2.add_response("delete_objects", {"Errors": [{"Key": "b", "Message": "Locked"}]})

    bucket.delete([])
    with pytest.raises(StorageError, match="1 files: Locked"):
        bucket.delete(f"photos/{n}" for n in range(1001))


def test_the_files_of_one_folder(bucket, r2):
    day = datetime(2026, 12, 29, tzinfo=UTC)
    found = {"Contents": [{"Key": "photos/1/a.jpg", "LastModified": day}]}
    r2.add_response("list_objects_v2", found, {"Bucket": "backups", "Prefix": "photos/"})

    assert bucket.files("photos") == {"photos/1/a.jpg": day}


def test_a_file_is_saved_under_its_name(bucket, r2):
    r2.add_response("put_object", {}, {"Bucket": "backups", "Key": "natstat/games/a.json.gz", "Body": b"games"})
    bucket.save_file("natstat/games/a.json.gz", b"games")


def test_the_size_of_every_file_together(bucket, r2):
    pages = [{"IsTruncated": True, "NextContinuationToken": "2", "Contents": [{"Key": "a", "Size": 5}]}, {}]
    r2.add_response("list_objects_v2", pages[0], {"Bucket": "backups"})
    r2.add_response("list_objects_v2", pages[1], {"Bucket": "backups", "ContinuationToken": "2"})
    assert bucket.size() == 5
