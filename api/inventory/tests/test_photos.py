"""Photos of cards, through the addresses the web app calls. test_photo_files.py has what a file may hold."""

from contextlib import suppress
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from conftest import GPS, jpeg
from inventory import services
from inventory.models import Inventory, InventoryItem, ItemPhoto
from inventory.rules.photos import MOST_BYTES, MOST_PHOTOS
from shared.errors import Refused, Unavailable

pytestmark = pytest.mark.django_db

SIZES = {"size": 900, "small_size": 90}


@pytest.fixture
def call(client, user, django_capture_on_commit_callbacks):
    client.force_login(user)

    def call(method, path, body=None, status=200):
        body = "" if body is None else client._encode_json(body, "application/json")
        with django_capture_on_commit_callbacks(execute=True):
            response = client.generic(method, f"/api/inventory{path}", body, content_type="application/json")
        assert response.status_code == status, response.content
        return response.json() if response.content else None

    return call


@pytest.fixture
def main(user):
    return Inventory.objects.create(user=user, name="Main")


@pytest.fixture
def item(user, main, versions):
    return InventoryItem.objects.create(user=user, inventory=main, variant_id=versions["1", "Gold Foil"]).pk


@pytest.fixture
def send(call, item, store, user):
    """What the browser does: asks for links, sends both files and says that it's done."""

    def send(side="other", large=None, small=None, status=201, of=None):
        path = f"/items/{of or item}/photos"
        upload = call("POST", f"{path}/upload", SIZES, 201)["upload"]
        store.put(f"incoming/{user.pk}/{upload}.jpg", large or jpeg())
        store.put(f"incoming/{user.pk}/{upload}-small.jpg", small or jpeg(360, 480))
        return call("POST", path, {"upload": upload, "side": side}, status)

    return send


def test_a_photo_goes_straight_to_the_store_and_is_kept(call, item, send, store, user):
    links = call("POST", f"/items/{item}/photos/upload", SIZES, 201)
    waiting = f"https://store.example/incoming/{user.pk}/{links['upload']}"
    assert (links["url"], links["small_url"]) == (f"{waiting}.jpg?size=900", f"{waiting}-small.jpg?size=90")

    (photo,) = send("front")["photos"]

    row = ItemPhoto.objects.get()
    assert row.storage_key.startswith(f"photos/{user.pk}/")
    assert row.size == len(jpeg()) + len(jpeg(360, 480))
    assert set(store.saved) == {f"{row.storage_key}.jpg", f"{row.storage_key}-small.jpg"}
    assert photo == {
        "id": row.pk,
        "side": "front",
        "url": f"https://store.example/{row.storage_key}.jpg?view",
        "small_url": f"https://store.example/{row.storage_key}-small.jpg?view",
    }


@pytest.mark.parametrize(
    ("files", "reason"),
    [
        ({"large": jpeg(extra=GPS)}, "more than the picture"),
        ({"small": jpeg(360, 480, extra=GPS)}, "more than the picture"),
        ({"large": b"GIF89a"}, "not a JPEG"),
        ({"large": jpeg(2001, 10)}, "more than 2000 pixels"),
        ({"small": jpeg(10, 481)}, "more than 480 pixels"),
    ],
)
def test_a_file_that_is_no_plain_picture_is_deleted_at_once(send, store, files, reason):
    assert reason in send("front", **files, status=409)["detail"]

    assert not store.saved
    assert not ItemPhoto.objects.exists()


def test_an_upload_that_never_arrived_and_one_of_someone_else(call, item, store, other_user):
    upload = "a" * 32
    store.put(f"incoming/{other_user.pk}/{upload}.jpg", jpeg())
    store.put(f"incoming/{other_user.pk}/{upload}-small.jpg", jpeg(360, 480))

    answer = call("POST", f"/items/{item}/photos", {"upload": upload, "side": "front"}, 409)

    assert "didn’t arrive" in answer["detail"]
    assert len(store.saved) == 2


@pytest.mark.parametrize(
    "sizes", [{"size": MOST_BYTES + 1, "small_size": 1}, {"size": 1, "small_size": MOST_BYTES + 1}, {"size": 0, "small_size": 1}]
)
def test_a_file_that_is_too_large_gets_no_link(call, item, sizes):
    call("POST", f"/items/{item}/photos/upload", sizes, 422)


def test_a_new_front_replaces_the_old_one(send, store):
    old = send("front")["photos"][0]["id"]
    send("back")
    send("other")
    photos = send("front")["photos"]

    assert [photo["side"] for photo in photos] == ["front", "back", "other"]
    assert old not in [photo["id"] for photo in photos]
    assert len(store.saved) == 6


def test_a_full_card_can_still_get_a_better_front(send, store):
    send("front")
    for _ in range(MOST_PHOTOS - 1):
        send()

    assert "10 photos" in send(status=409)["detail"]
    assert "10 photos" in send("back", status=409)["detail"]
    assert len(send("front")["photos"]) == MOST_PHOTOS
    assert len(store.saved) == 2 * MOST_PHOTOS


def test_each_copy_has_its_own_photos(call, send, item, main, user, versions):
    other = InventoryItem.objects.create(user=user, inventory=main, variant_id=versions["1", "Gold Foil"]).pk
    send("back")
    send("other")
    send("front", of=other)

    copies = {copy["id"]: copy for copy in call("GET", f"/{main.pk}/items")["lines"][0]["items"]}
    back, front = (ItemPhoto.objects.get(side=side).storage_key for side in ("back", "front"))
    assert (copies[item]["photos"], copies[item]["picture"]) == (2, f"https://store.example/{back}-small.jpg?view")
    assert (copies[other]["photos"], copies[other]["picture"]) == (1, f"https://store.example/{front}-small.jpg?view")
    # A sold card keeps its photos.
    InventoryItem.objects.filter(pk=item).update(sold_on="2026-06-14")
    assert len(call("GET", f"/items/{item}/photos")["photos"]) == 2


def test_removing_a_photo_or_its_card_deletes_the_files(call, send, item, store):
    first = send("front")["photos"][0]["id"]
    second = send("back")["photos"][1]["id"]

    assert [photo["id"] for photo in call("DELETE", f"/photos/{first}")["photos"]] == [second]
    assert len(store.saved) == 2
    call("DELETE", f"/photos/{first}", status=404)

    call("POST", "/items/remove", {"items": [item]}, 204)
    assert not store.saved
    assert not ItemPhoto.objects.exists()


@pytest.fixture
def at_once(monkeypatch):
    """A test never commits, so this runs what waits for that right away. An error there stops nothing."""

    def on_commit(run, robust):
        assert robust
        with suppress(Unavailable):
            run()

    monkeypatch.setattr("inventory.services.transaction.on_commit", on_commit)


@pytest.mark.parametrize("given", ["{}.jpg", "{}-small.jpg", "https://store.example/bucket/{}.jpg?X-Amz-Date=1&view"])
def test_an_admin_can_remove_anyones_photo(send, store, capsys, at_once, given):
    send()
    send("front")
    kept, gone = ItemPhoto.objects.order_by("pk")
    file = given.format(gone.storage_key)

    call_command("remove_photo", file)
    assert "which collector added on" in capsys.readouterr().out
    assert ItemPhoto.objects.count() == 2

    call_command("remove_photo", file, "--yes")

    assert "Removed photos/" in capsys.readouterr().out

    assert list(ItemPhoto.objects.all()) == [kept]
    assert set(store.saved) == {f"{kept.storage_key}.jpg", f"{kept.storage_key}-small.jpg"}
    for missing in (file, "photos/1/no-such-photo.jpg", "nothing"):
        with pytest.raises(CommandError, match="No card has this photo"):
            call_command("remove_photo", missing, "--yes")


def test_an_admin_hears_when_the_files_are_still_there(send, store, monkeypatch, at_once):
    send()
    file = f"{ItemPhoto.objects.get().storage_key}.jpg"

    def broken(_):
        raise Unavailable("no answer")

    monkeypatch.setattr(store, "delete", broken)
    with pytest.raises(CommandError, match="still has its files"):
        call_command("remove_photo", file, "--yes")
    assert not ItemPhoto.objects.exists()


def test_a_card_that_is_not_removed_keeps_its_photos(call, send, item, store):
    send("front")

    call("POST", "/items/remove", {"items": [item, 10**9]}, 404)

    assert len(store.saved) == 2 and ItemPhoto.objects.exists()


def test_a_card_that_is_removed_during_the_upload_leaves_no_files(send, store, item, monkeypatch):
    def move(file, name):
        InventoryItem.objects.all().delete()
        store.put(name, store.saved.pop(file.name))

    monkeypatch.setattr(store, "move", move)

    send("front", status=404)
    assert not store.saved


def test_a_store_that_does_not_answer(call, send, item, store, monkeypatch):
    photo = send("front")["photos"][0]["id"]

    def broken(*_):
        raise Unavailable("secret reason")

    monkeypatch.setattr(store, "delete", broken)
    # The photo is gone for the user, and tidy_photos deletes its files later.
    assert call("DELETE", f"/photos/{photo}")["photos"] == []
    assert len(store.saved) == 2

    monkeypatch.setattr(store, "read", broken)
    assert "secret" not in send("front", status=503)["detail"]


def test_a_full_site_takes_no_more(call, item, send, monkeypatch):
    send("front")
    monkeypatch.setattr(services, "ALL_PHOTOS", ItemPhoto.objects.get().size + 989)
    assert "no room" in call("POST", f"/items/{item}/photos/upload", SIZES, 409)["detail"]

    monkeypatch.setattr(services, "ALL_PHOTOS", ItemPhoto.objects.get().size + 990)
    call("POST", f"/items/{item}/photos/upload", SIZES, 201)


def test_a_site_without_a_store_works_without_photos(call, item, main, monkeypatch):
    assert call("GET", "")["takes_photos"]
    monkeypatch.setattr("config.photos.photo_store", lambda: None)

    assert not call("GET", "")["takes_photos"]
    copy = call("GET", f"/{main.pk}/items")["lines"][0]["items"][0]
    assert (copy["photos"], copy["picture"]) == (0, None)
    assert "take photos yet" in call("GET", f"/items/{item}/photos", status=409)["detail"]
    assert services.tidy_photos(timezone.now()) == 0
    call("POST", "/items/remove", {"items": [item]}, 204)


def test_the_new_cards_come_back_to_add_photos_to(call, main, versions):
    body = {"version_id": versions["1", "Gold Foil"], "copies": [{"sku": "B"}, {"sku": "A"}]}

    added = call("POST", f"/{main.pk}/items", body, 201)["items"]

    assert [InventoryItem.objects.get(pk=pk).sku for pk in added] == ["B", "A"]


def test_the_number_of_queries_does_not_grow_with_the_photos(call, send, main, user, versions):
    def count():
        with CaptureQueriesContext(connection) as queries:
            call("GET", f"/{main.pk}/items")
        return len(queries)

    send("front")
    before = count()
    for name in ("Refractor", "Base"):
        card = InventoryItem.objects.create(user=user, inventory=main, variant_id=versions["1", name]).pk
        for side in ("front", "back", "other", "other"):
            send(side, of=card)

    assert count() == before


def test_only_old_files_without_a_photo_are_tidied_away(send, store):
    send("front")
    now = timezone.now()
    store.put("photos/1/old.jpg", b"", now - timedelta(days=2))
    store.put("photos/1/new.jpg", b"", now - timedelta(hours=1))
    store.put("incoming/1/old.jpg", b"", now - timedelta(days=2))  # R2 deletes these itself
    for name in ItemPhoto.objects.values_list("storage_key", flat=True):
        store.times[f"{name}.jpg"] = store.times[f"{name}-small.jpg"] = now - timedelta(days=9)

    assert services.tidy_photos(now) == 1
    assert "photos/1/old.jpg" not in store.saved
    assert len(store.saved) == 4


def test_nothing_is_tidied_away_when_the_database_has_no_photos(store):
    """Most likely it is a new or half restored database, and every photo would be lost."""
    store.put("photos/1/old.jpg", b"", timezone.now() - timedelta(days=2))

    with pytest.raises(Refused, match="Nothing was deleted"):
        services.tidy_photos(timezone.now())
    assert store.saved


def test_how_many_uploads_someone_can_start_is_limited(call, item, settings):
    cache.clear()
    path = f"/items/{item}/photos/upload"
    settings.ACCOUNT_RATE_LIMITS = {"photo": "2/m/user", "photos_a_day": "3/d/user,9/d/key"}
    answers = [call("POST", path, SIZES, status) for status in (201, 201, 409)]
    assert "Wait a minute" in answers[2]["detail"]

    settings.ACCOUNT_RATE_LIMITS = {"photo": "9/m/user", "photos_a_day": "3/d/user,9/d/key"}
    answers = [call("POST", path, SIZES, status) for status in (201, 409)]
    assert answers[1]["detail"] == "Today’s limit for photos is reached. Go on tomorrow."
