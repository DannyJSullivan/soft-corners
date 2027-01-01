"""Every call that needs a signed-in user, tried by a stranger, without signing in, and with a bad request.

A new call fails test_every_call_is_listed until it is added to CALLS, or to PUBLIC if anyone may see it.
"""

import json
from dataclasses import dataclass, field

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from accounts.models import Role
from accounts.queries import sign_new_email
from config.api import api
from config.tests.test_cookies import POLICY
from conftest import jpeg
from inventory.models import Inventory, InventoryItem, InventoryValue, ItemPhoto, Purchase
from pricing.models import PricePoint, PriceSource

pytestmark = pytest.mark.django_db

PUBLIC = {"hello", "search_cards", "filter_options", "list_graders", "get_card", "get_player", "search_players"}


@dataclass(frozen=True)
class Call:
    method: str
    path: str
    body: dict | None = None
    # What a stranger gets. 404 = the call names something of the owner's.
    stranger: int = 404
    bad: dict = field(default_factory=dict)  # the path, body or file of a request that is refused with 422
    file: str | None = None  # sent instead of a body


ITEMS = {"items": ["ITEM"]}
UPLOAD = "0123456789abcdef" * 2
CARDS = "Inventory,Release,Set,Card number,SKU\nMine,2026 Brand Series 1,Base Set,1,SECRET-1"
CALLS = {
    "save_theme": Call("PUT", "/account/theme", {"theme": "light"}, 204, {"body": {"theme": "pink"}}),
    "save_grading_fees": Call("PUT", "/account/grading-fees", {"count": False}, 204, {"body": {"count": "x"}}),
    # accounts/tests/test_new_email.py has the right password.
    "send_change_link": Call(
        "POST", "/account/new-email", {"email": "x@example.com", "password": "wrong"}, 409, {"body": {"email": "x"}}
    ),
    "check_change_link": Call("POST", "/account/change-email/check", {"key": "LINK"}, bad={"body": {}}),
    "change_email": Call("POST", "/account/change-email", {"key": "LINK"}, bad={"body": {}}),
    "get_overview": Call("GET", "/inventory", stranger=200),
    "create_inventory": Call("POST", "/inventory", {"name": "Main"}, 201, {"body": {"name": " "}}),
    "save_columns": Call("PUT", "/inventory/columns", {"columns": ["sku"]}, 204, {"body": {"columns": ["no"]}}),
    "export_cards": Call("GET", "/inventory/export", stranger=200),
    "preview_import": Call("POST", "/inventory/import/preview", None, 200, {"file": None}, CARDS),
    "import_cards": Call("POST", "/inventory/import", None, 200, {"file": None}, CARDS),
    "owned_versions": Call("GET", "/inventory/owned?card=CARD", None, 200, {"path": "/inventory/owned"}),
    "player_cards": Call("GET", "/inventory/players/PERSON", stranger=200),
    "rename_inventory": Call("PATCH", "/inventory/INVENTORY", {"name": "Mine"}, bad={"body": {}}),
    "delete_inventory": Call("DELETE", "/inventory/EMPTY"),
    "get_inventory": Call("GET", "/inventory/INVENTORY/items", bad={"path": "/inventory/INVENTORY/items?page=0"}),
    "add_copies": Call(
        "POST", "/inventory/INVENTORY/items", {"version_id": "VERSION", "copies": [{}]}, bad={"body": {"copies": []}}
    ),
    "edit_items": Call("PATCH", "/inventory/items", {**ITEMS, "changes": {"notes": "x"}}, bad={"body": {"items": []}}),
    "remove_items": Call("POST", "/inventory/items/remove", ITEMS, bad={"body": {"items": []}}),
    "sell_items": Call(
        "POST", "/inventory/items/sell", {"sold_on": "2026-06-14", "sales": [{**ITEMS, "price": 5}]},
        bad={"body": {"sold_on": "2026-06-14", "sales": []}},
    ),
    "undo_sale": Call("POST", "/inventory/items/undo-sale", ITEMS, bad={"body": {"items": []}}),
    "get_photos": Call("GET", "/inventory/items/ITEM/photos"),
    "start_upload": Call(
        "POST", "/inventory/items/ITEM/photos/upload", {"size": 9, "small_size": 9}, bad={"body": {"size": 10**9}}
    ),
    "add_photo": Call(
        "POST", "/inventory/items/ITEM/photos", {"upload": UPLOAD, "side": "front"},
        bad={"body": {"upload": "../../2/a", "side": "front"}},
    ),
    "remove_photo": Call("DELETE", "/inventory/photos/PHOTO"),
    "get_purchases": Call("GET", "/inventory/purchases", stranger=200),
    "get_purchase": Call("GET", "/inventory/purchases/PURCHASE"),
    "update_purchase": Call(
        "PATCH", "/inventory/purchases/PURCHASE", {"total_cost": 9, "shares": [{"item_id": "ITEM", "share": 1}]},
        bad={"body": {"total_cost": -1}},
    ),
    "owned_lines": Call("GET", "/inventory/lines?card=CARD", None, 200, {"path": "/inventory/lines"}),
    "daily_values": Call("GET", "/inventory/INVENTORY/values"),
    "saved_sales": Call("GET", "/sales?card=CARD", None, 200, {"path": "/sales?card=x"}),
    "save_sale": Call(
        "POST", "/sales", {"version_id": "VERSION", "price": 5, "sold_on": "2026-06-14"}, 204, {"body": {"price": -1}}
    ),
    "remove_sale": Call("DELETE", "/sales/SALE"),
    "get_download": Call("GET", "/privacy/download", stranger=200),
    "photo_links": Call("GET", "/privacy/download/photos?photo=PHOTO", None, 200, {"path": "/privacy/download/photos"}),
    # privacy/tests has the right password.
    "delete_account": Call(
        "POST", "/privacy/delete-account", {"password": "wrong"}, 409, {"body": {"password": None}}
    ),
}


@pytest.fixture
def ids(user, versions, store):
    version = versions["1", "Gold Foil"]
    main, empty = (Inventory.objects.create(user=user, name=name) for name in ("Main", "Secret name"))
    purchase = Purchase.objects.create(user=user, source="Secret seller", total_cost=5)
    item = InventoryItem.objects.create(
        user=user, inventory=main, variant_id=version, sku="SECRET-1", storage_location="Secret box",
        purchase=purchase, purchase_price=5,
    )  # fmt: skip
    InventoryValue.objects.create(
        inventory=main, as_of=timezone.now().date(), market_value=5, cost_basis=0, priced_items=1, unpriced_items=0
    )
    sale = PricePoint.objects.create(
        owner=user, variant_id=version, source=PriceSource.objects.get(code="manual"), price=5,
        as_of="2026-06-14", source_url="https://secret.example/1",
    )  # fmt: skip
    photo = ItemPhoto.objects.create(item=item, side="back", storage_key=f"photos/{user.pk}/secret", size=9)
    store.put(f"incoming/{user.pk}/{UPLOAD}.jpg", jpeg())
    store.put(f"incoming/{user.pk}/{UPLOAD}-small.jpg", jpeg(480, 360))
    return {"PHOTO": photo.pk, "SALE": sale.pk, "PURCHASE": purchase.pk, "INVENTORY": main.pk, "EMPTY": empty.pk, "ITEM": item.pk, "VERSION": version, "CARD": item.variant.card_id,
            "PERSON": item.variant.card.cardperson_set.get().person_id,
            "LINK": json.dumps(sign_new_email(user, "x@example.com"))}


@pytest.fixture
def send(ids):
    def send(browser, call, **changed):
        path, body = changed.get("path", call.path), changed.get("body", call.body)
        body = "" if body is None else json.dumps(body)
        for name, pk in ids.items():
            path, body = path.replace(name, str(pk)), body.replace(f'"{name}"', str(pk))
        if call.file:
            file = changed.get("file", call.file)
            return browser.post(f"/api{path}", {"file": SimpleUploadedFile("cards.csv", file.encode())} if file else {})
        return browser.generic(call.method, f"/api{path}", body, content_type="application/json")

    return send


def signed_in(user, **options):
    browser = Client(**options)
    browser.force_login(user)
    return browser


MODELS = (Inventory, InventoryItem, Purchase, PricePoint, ItemPhoto)


def everything():
    return [list(model.objects.order_by("pk").values()) for model in MODELS]


def test_every_call_is_listed():
    operations = {
        operation["operationId"] for path in api.get_openapi_schema()["paths"].values() for operation in path.values()
    }

    assert operations == PUBLIC | set(CALLS)


@pytest.mark.parametrize("name", CALLS)
def test_a_stranger_cannot_read_or_change_anything(name, send, other_user, user):
    before = everything()

    response = send(signed_in(other_user), CALLS[name])

    assert response.status_code == CALLS[name].stranger, response.content
    assert b"ecret" not in response.content and b"SECRET" not in response.content
    owners = [
        [row for row in rows if "item_id" in row or user.pk in (row.get("user_id"), row.get("owner_id"))]
        for rows in everything()
    ]
    assert owners == before
    user.refresh_from_db()
    assert user.preferences == {}
    if name in ("owned_versions", "player_cards", "owned_lines", "saved_sales", "get_purchases", "photo_links"):
        assert response.json() == []


@pytest.mark.parametrize("name", [name for name, call in CALLS.items() if call.stranger == 404])
def test_a_stranger_gets_the_same_answer_as_for_something_missing(name, send, other_user, ids):
    browser = signed_in(other_user)
    theirs = send(browser, CALLS[name])

    ids.update({"INVENTORY": 10**9, "EMPTY": 10**9, "ITEM": 10**9, "SALE": 10**9, "PURCHASE": 10**9, "PHOTO": 10**9})

    missing = send(browser, CALLS[name])
    assert (missing.status_code, missing.content) == (theirs.status_code, theirs.content)


@pytest.mark.parametrize("name", CALLS)
def test_nothing_works_without_signing_in(name, send):
    before = everything()

    response = send(Client(), CALLS[name])

    assert response.status_code == 401
    assert response["Cache-Control"] == "private, no-store"
    assert everything() == before


@pytest.mark.parametrize("name", [name for name, call in CALLS.items() if call.method != "GET"])
def test_another_site_cannot_send_it(name, send, user):
    before = everything()

    response = send(signed_in(user, enforce_csrf_checks=True), CALLS[name])

    assert response.status_code == 403
    assert response["Cache-Control"] == "private, no-store"
    assert everything() == before


@pytest.mark.parametrize("name", CALLS)
def test_no_answer_is_ever_kept(name, send, user, other_user):
    call = CALLS[name]
    answers = [send(signed_in(user), call), send(signed_in(other_user), call)]
    if call.bad:
        answers.append(send(signed_in(user), call, **call.bad))
        assert answers[-1].status_code == 422

    assert {answer["Cache-Control"] for answer in answers} == {"private, no-store"}
    assert {cookie for answer in answers for cookie in answer.cookies} <= POLICY
    # Main is taken and the passwords are wrong, so those are a 409.
    assert answers[0].status_code < 300 or name in ("create_inventory", "delete_account", "send_change_link")


def test_a_stranger_cannot_mix_their_own_with_someone_elses(ids, other_user, client):
    mine = Inventory.objects.create(user=other_user, name="Mine")
    card = InventoryItem.objects.create(user=other_user, inventory=mine, variant_id=ids["VERSION"])
    client.force_login(other_user)
    before = everything()

    def patch(items, **changes):
        body = {"items": items, "changes": changes}
        return client.patch("/api/inventory/items", body, content_type="application/json").status_code

    # Both cards at once, their own card into someone else's inventory, and the other way round.
    assert patch([card.pk, ids["ITEM"]], notes="x") == 404
    assert patch([card.pk], inventory_id=ids["INVENTORY"]) == 404
    assert patch([ids["ITEM"]], inventory_id=mine.pk) == 404
    # Their own card into someone else's purchase, new or old, and someone else's card into a sale or a purchase.
    assert patch([card.pk], purchase=ids["PURCHASE"]) == 404
    assert patch([card.pk, ids["ITEM"]], purchase={"total_cost": 5}) == 404
    added = {"version_id": ids["VERSION"], "copies": [{}], "purchase": ids["PURCHASE"]}
    assert client.post(f"/api/inventory/{mine.pk}/items", added, content_type="application/json").status_code == 404
    sales = {"sold_on": "2026-06-14", "sales": [{"items": [card.pk], "price": 1}, {"items": [ids["ITEM"]], "price": 1}]}
    assert client.post("/api/inventory/items/sell", sales, content_type="application/json").status_code == 404
    remove = {"items": [card.pk, ids["ITEM"]]}
    assert client.post("/api/inventory/items/remove", remove, content_type="application/json").status_code == 404
    assert everything() == before


def test_a_sku_that_someone_else_uses_is_free(ids, other_user, client):
    mine = Inventory.objects.create(user=other_user, name="Mine")
    client.force_login(other_user)
    body = {"version_id": ids["VERSION"], "copies": [{"sku": "SECRET-1"}]}

    response = client.post(f"/api/inventory/{mine.pk}/items", body, content_type="application/json")

    assert response.status_code == 201


def test_an_admin_is_a_stranger_too(ids, other_user, send):
    other_user.role = Role.ADMIN
    other_user.save()

    assert send(signed_in(other_user), CALLS["get_inventory"]).status_code == 404
