"""Keeping cards, through the addresses the web app calls. config/tests/test_private.py has the strangers."""

import pytest
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext

from catalog.models import CardPerson, CardSearch, GraderGrade
from inventory import services
from inventory.models import Inventory, InventoryItem
from inventory.queries import PAGE_SIZES
from people.models import Person, Team

GOLD, REFRACTOR = ("1", "Gold Foil"), ("1", "Refractor")


@pytest.fixture
def send(client, user):
    client.force_login(user)

    def send(method, path, body=None, status=204):
        response = client.generic(
            method, f"/api/inventory{path}", "" if body is None else client._encode_json(body, "application/json"),
            content_type="application/json",
        )  # fmt: skip
        assert response.status_code == status, response.content
        return response.json() if response.content else None

    return send


@pytest.fixture
def main(send):
    return send("POST", "", {"name": "Main"}, 201)["id"]


@pytest.fixture
def add(send, main, versions):
    def add(version=GOLD, *copies, status=201, inventory=None, **shared):
        body = {"version_id": versions[version], "copies": copies or [{}], **shared}
        return send("POST", f"/{inventory or main}/items", body, status)

    return add


@pytest.fixture
def page(client, main):
    def page(inventory=None, **params):
        response = client.get(f"/api/inventory/{inventory or main}/items", params)
        assert response.status_code == 200, response.content
        return response.json()

    return page


def grade(code):
    return GraderGrade.objects.get(code=code).pk


def names(page):
    return [(line["card"]["number"], line["version"]["name"]) for line in page["lines"]]


def ids(page):
    return [item["id"] for line in page["lines"] for item in line["items"]]


# --- inventories -----------------------------------------------------------------------


def test_several_inventories(send, add, main):
    sale = send("POST", "", {"name": "  For   sale "}, 201)
    assert (sale["name"], sale["copies"]) == ("For sale", 0)
    add(GOLD, {}, {})

    assert [(i["name"], i["copies"]) for i in send("GET", "", status=200)["inventories"]] == [("Main", 2), ("For sale", 0)]

    send("PATCH", f"/{sale['id']}", {"name": "Sold soon"})
    assert send("PATCH", f"/{sale['id']}", {"name": "Main"}, 409)["detail"] == "You already have an inventory called Main."
    assert send("POST", "", {"name": "Main"}, 409)["detail"] == "You already have an inventory called Main."
    assert Inventory.objects.get(pk=sale["id"]).name == "Sold soon"


def test_only_an_empty_inventory_can_be_deleted(send, add, page, main):
    add()
    assert "still has cards" in send("DELETE", f"/{main}", status=409)["detail"]
    assert InventoryItem.objects.count() == 1

    send("POST", "/items/remove", {"items": ids(page())})
    send("DELETE", f"/{main}")
    assert not Inventory.objects.exists()


# --- adding ----------------------------------------------------------------------------


def test_twelve_copies_are_twelve_rows_and_one_line(add, page):
    add(GOLD, *({"sku": f"PD25-{n:03}", "serial_number": n} for n in range(1, 13)), storage_location="Binder 1")

    assert InventoryItem.objects.count() == 12
    found = page()
    (line,) = found["lines"]
    assert (line["copies"], len(line["items"])) == (12, 12)
    assert (line["skus"], line["serials"]) == ("PD25-001 to 012", "1/50, 2/50 and 10 more")
    assert (found["copies"], found["players"], found["found"], found["page_count"]) == (12, 1, 12, 1)


def test_copies_share_a_line_when_version_grading_and_place_are_the_same(add, page):
    add(GOLD, storage_location="Box", condition="near_mint", notes="one")
    add(GOLD, storage_location=" Box ", condition="near_mint", notes="two")
    add(REFRACTOR, storage_location="Box", condition="near_mint")
    add(GOLD, storage_location="Binder", condition="near_mint")
    add(GOLD, storage_location="Box", condition="poor")
    add(GOLD, storage_location="Box", grade_id=grade("psa-9"))
    add(GOLD)

    assert sorted(line["copies"] for line in page()["lines"]) == [1, 1, 1, 1, 1, 2]


def test_a_graded_card_links_to_its_slab(add, page):
    add(GOLD, {"cert_number": "00123"}, grade_id=grade("psa-9"))
    add(GOLD, {"cert_number": "77"}, grade_id=grade("sgc-10"))
    add(GOLD, {}, grade_id=grade("bgs-10-black"))

    lines = {line["grade"]["name"]: line for line in page()["lines"]}
    slabs = {name: (line["items"][0]["slab_url"], line["has_slab_pages"]) for name, line in lines.items()}
    assert slabs == {
        "PSA 9": ("https://www.psacard.com/cert/00123/psa", True),
        "SGC 10": ("https://www.gosgc.com/cert-code-lookup", False),
        "BGS 10 Black Label": (None, True),
    }


@pytest.mark.parametrize(
    ("copies", "shared", "reason"),
    [
        ([{"serial_number": 51}], {}, "Only 50 of these were made"),
        ([{"cert_number": "1"}], {}, "Only a graded card has a slab number."),
        ([{"cert_number": "1"}], {"condition": "poor"}, "Only a graded card has a slab number."),
        ([{"sku": "A1"}, {"sku": " A1 "}], {}, "Two of these copies have the SKU A1."),
        ([{"sku": "new"}, {"sku": "taken"}], {}, "You already have a card with the SKU taken."),
        ([{}], {"grade_id": 9999}, "There is no such grade."),
        ([{}], {"grade_id": 1, "condition": "poor"}, "A card is graded or raw, not both."),
    ],
)
def test_what_cannot_be_added(add, copies, shared, reason):
    add(REFRACTOR, {"sku": "taken"})

    assert reason in add(GOLD, *copies, **shared, status=409)["detail"]
    assert InventoryItem.objects.count() == 1


@pytest.mark.parametrize("sku", ["7", "BOX 4/red #12", "Ünï-1", "a" * 100, "001"])
def test_a_sku_can_have_any_format_or_be_left_out(add, page, sku):
    add(GOLD, {"sku": sku}, {"sku": ""}, {"sku": None}, {})

    assert [item["sku"] for item in page()["lines"][0]["items"]] == [sku, None, None, None]


def test_a_number_that_the_catalog_has_no_print_run_for(add, page):
    add(REFRACTOR, {"serial_number": 1234})

    assert page()["lines"][0]["serials"] == "1234"


@pytest.mark.parametrize("copies", [0, 101])
def test_between_1_and_100_copies_at_once(send, main, versions, copies):
    send("POST", f"/{main}/items", {"version_id": versions[GOLD], "copies": [{}] * copies}, 422)


def test_only_a_published_card_can_be_added(add):
    CardSearch.objects.all().delete()

    add(status=404)


# --- editing, moving and removing ------------------------------------------------------


def test_editing_changes_only_what_is_sent(send, add, page):
    add(GOLD, {"sku": "A1", "serial_number": 7}, storage_location="Box", notes="kept", condition="poor")
    (item,) = ids(page())

    send("PATCH", "/items", {"items": [item], "changes": {"sku": "A2", "storage_location": ""}})

    row = InventoryItem.objects.get()
    assert (row.sku, row.storage_location) == ("A2", None)
    assert (row.serial_number, row.notes, row.condition) == (7, "kept", "poor")


def test_a_card_that_comes_back_from_grading_and_out_of_its_slab(send, add, page):
    add(GOLD, condition="near_mint")
    (item,) = ids(page())

    send("PATCH", "/items", {"items": [item], "changes": {"grade_id": grade("psa-10"), "cert_number": "0012"}})
    row = InventoryItem.objects.get()
    assert (row.condition, row.grade.code, row.cert_number) == (None, "psa-10", "0012")

    # Correcting the grade keeps the slab number.
    send("PATCH", "/items", {"items": [item], "changes": {"grade_id": grade("psa-9")}})
    assert InventoryItem.objects.get().cert_number == "0012"

    send("PATCH", "/items", {"items": [item], "changes": {"condition": "near_mint"}})
    row = InventoryItem.objects.get()
    assert (row.condition, row.grade, row.cert_number) == ("near_mint", None, None)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"sku": "B1"}, "You already have a card with the SKU B1."),
        ({"serial_number": 51}, "Only 50 of these were made"),
        ({"cert_number": "5", "condition": "poor"}, "A card is graded or raw, not both."),
        ({"cert_number": "5"}, "Only a graded card has a slab number."),
        ({"grade_id": 1, "condition": "poor"}, "A card is graded or raw, not both."),
    ],
)
def test_what_an_edit_cannot_do(send, add, page, changes, reason):
    add(GOLD, {"sku": "A1"})
    add(REFRACTOR, {"sku": "B1"})
    item = InventoryItem.objects.get(sku="A1").pk

    assert reason in send("PATCH", "/items", {"items": [item], "changes": changes}, 409)["detail"]
    assert InventoryItem.objects.get(pk=item).sku == "A1"


def test_several_cards_at_once(send, add, page):
    add(GOLD, {"sku": "A1"}, {"sku": "A2"}, {"sku": "A3"})
    sale = send("POST", "", {"name": "For sale"}, 201)["id"]
    first, second, _ = ids(page())
    both = [first, second]

    assert "one card" in send("PATCH", "/items", {"items": both, "changes": {"sku": "B"}}, 409)["detail"]
    send("PATCH", "/items", {"items": both, "changes": {"inventory_id": sale, "storage_location": "Shelf"}})

    assert (page()["copies"], ids(page(sale))) == (1, both)
    assert page(sale)["lines"][0]["place"] == "Shelf"
    assert send("GET", "", status=200)["places"] == ["Shelf"]

    send("POST", "/items/remove", {"items": both})
    assert [item.sku for item in InventoryItem.objects.all()] == ["A3"]


def test_an_inventory_deleted_in_another_window(user, versions):
    """The database checks the inventory when the transaction ends, which has to give a reason too."""
    inventory = Inventory.objects.create(user=user, name="Gone")
    with pytest.raises(services.NotFound), services._saving_cards(user, []):
        with transaction.atomic():
            InventoryItem.objects.create(user=user, inventory_id=inventory.pk + 1, variant_id=versions[GOLD])
            connection.check_constraints()
    with pytest.raises(IntegrityError), services._saving_cards(user, []):
        InventoryItem.objects.create(user=user, inventory=inventory)  # names no card, which is a bug


# --- the list --------------------------------------------------------------------------


@pytest.fixture
def filled(add):
    add(("1", "Base"), {"sku": "PD25-008"}, {"sku": "PD25-009"}, condition="near_mint", storage_location="Binder 1")
    add(GOLD, {"sku": "XY/7", "serial_number": 23}, grade_id=grade("psa-9"), storage_location="Slab box")
    add(("2", "Refractor"), {"sku": "ZZ"}, condition="poor")
    add(("10", "Gold Foil"), {"serial_number": 3}, grade_id=grade("psa-10"), storage_location="binder 2")


ALL = {("1", "Base"), ("1", "Gold Foil"), ("2", "Refractor"), ("10", "Gold Foil")}


@pytest.mark.parametrize(
    ("find", "found"),
    [
        ("", ALL),
        ("exam", {("1", "Base"), ("1", "Gold Foil"), ("10", "Gold Foil")}),
        ("EXÁMPLE gold", {("1", "Gold Foil"), ("10", "Gold Foil")}),
        ("d25-0", {("1", "Base")}),
        ("pd25-009", {("1", "Base")}),
        ("y/7", {("1", "Gold Foil")}),
        ("owls", {("2", "Refractor"), ("10", "Gold Foil")}),
        ("sampler zz", {("2", "Refractor")}),
        ("series 1", ALL),
        ("nobody", set()),
        ("100%", set()),
        ("_", set()),
        ("\0", ALL),
    ],
)
def test_finding_a_card(filled, page, find, found):
    result = page(find=find)

    assert set(names(result)) == found
    assert result["copies"] == 5
    assert result["found"] == sum(line["copies"] for line in result["lines"])


def test_filters(filled, page):
    options = page()["options"]
    assert [team["name"] for team in options["teams"]] == ["Old Owls", "Test Club"]
    assert [(s["name"], s["release_name"]) for s in options["sets"]] == [("Base Set", "2026 Brand Series 1")]
    assert [p["name"] for p in options["parallels"] if not p["is_base"]] == ["Gold Foil", "Refractor"]
    assert [option["name"] for option in options["grades"]] == ["PSA 10", "PSA 9"]

    assert set(names(page(team=Team.objects.get(name="Old Owls").pk))) == {("2", "Refractor"), ("10", "Gold Foil")}
    assert set(names(page(set=options["sets"][0]["id"]))) == ALL
    assert page(set=999999)["lines"] == []
    assert names(page(parallel="Refractor")) == [("2", "Refractor")]
    assert set(names(page(grade="graded"))) == {("1", "Gold Foil"), ("10", "Gold Foil")}
    assert set(names(page(grade="raw"))) == {("1", "Base"), ("2", "Refractor")}
    assert names(page(grade=grade("psa-9"))) == [("1", "Gold Foil")]
    # Filters narrow the list and not the choices.
    assert page(parallel="Refractor")["options"] == options


@pytest.mark.parametrize(
    ("sort", "order"),
    [
        ("card", ["1", "1", "2", "10"]),
        ("number", ["1", "1", "2", "10"]),
        ("-number", ["10", "2", "1", "1"]),
        ("sku", ["1", "1", "2", "10"]),
        ("-sku", ["2", "1", "1", "10"]),  # no SKU is last either way
        ("condition", ["10", "1", "1", "2"]),
        ("-copies", ["1", "1", "2", "10"]),
        ("place", ["1", "10", "1", "2"]),
        ("serial", ["10", "1", "1", "2"]),
        ("team", ["2", "10", "1", "1"]),
        ("parallel", ["1", "1", "10", "2"]),
    ],
)
def test_sorting(filled, page, sort, order):
    assert [number for number, _ in names(page(sort=sort))] == order


def test_pages(filled, page, monkeypatch):
    monkeypatch.setitem(PAGE_SIZES, "table", 3)

    first, second, third = (page(page=number) for number in (1, 2, 3))

    assert [len(p["lines"]) for p in (first, second, third)] == [3, 1, 0]
    assert {p["page_count"] for p in (first, second, third)} == {2}
    assert set(names(first) + names(second)) == ALL


def test_a_binder_page_has_nine_pockets(add, page):
    for number in range(10):
        add(GOLD, {}, {}, storage_location=f"Box {number}")

    pages = [page(view="binder", page=number) for number in (1, 2)]

    assert [len(p["lines"]) for p in pages] == [9, 1]
    assert {p["page_count"] for p in pages} == {2}
    assert len(page()["lines"]) == 10


def test_the_number_of_queries_does_not_grow_with_the_cards(add, page, versions, send):
    def count(ask):
        with CaptureQueriesContext(connection) as queries:
            ask()
        return len(queries)

    asks = {
        "list": lambda: page(find="a", sort="-sku"),
        "overview": lambda: send("GET", "", status=200),
        "owned": lambda: send("GET", "/owned?card=1&card=2", status=200),
        "lines": lambda: send("GET", f"/lines?card={card}", status=200),
        "player": lambda: send("GET", f"/players/{player}", status=200),
        "adding": lambda: add(REFRACTOR, *[{}] * 100),
    }
    add(GOLD)
    card = InventoryItem.objects.get().variant.card_id
    player = CardPerson.objects.get(card=card).person_id
    before = {name: count(ask) for name, ask in asks.items()}
    for number, version in enumerate(versions):
        add(version, *({"sku": f"S{number}-{n}"} for n in range(20)), storage_location=f"Box {number}")

    assert {name: count(ask) for name, ask in asks.items()} == before
    assert before["list"] <= 15
    assert before["overview"] <= 4
    assert before["owned"] <= 3
    assert before["lines"] <= 9
    assert before["player"] <= 7


def test_which_versions_you_own(send, add, versions):
    sale = send("POST", "", {"name": "For sale"}, 201)["id"]
    add(GOLD, {}, {})
    add(GOLD, inventory=sale)
    add(("2", "Base"))
    card = InventoryItem.objects.first().variant.card_id

    assert send("GET", f"/owned?card={card}", status=200) == [
        {"card_id": card, "version_id": versions[GOLD], "copies": 3, "value": None, "unpriced": 3}
    ]


def test_your_cards_of_a_player(send, add, page, user, other_user, versions):
    """Ada is alone on card 1, and with Ben on card 10."""
    ada, ben = (Person.objects.get(display_name=name).pk for name in ("Ada Exámple", "Ben Sampler"))
    sale = send("POST", "", {"name": "For sale"}, 201)["id"]
    for version in (("10", "Base"), REFRACTOR, GOLD, ("2", "Base")):
        add(version)
    add(GOLD, {}, inventory=sale)
    sold = add(("1", "Base"))["items"][0]
    send("POST", "/items/sell", {"sold_on": "2026-06-14", "sales": [{"items": [sold], "price": 5}]})
    theirs = Inventory.objects.create(user=other_user, name="Main")
    InventoryItem.objects.create(user=other_user, inventory=theirs, variant_id=versions[GOLD])

    def cards(player):
        found = send("GET", f"/players/{player}", status=200)
        return [(row["card"]["number"], row["version"]["name"], row["copies"]) for row in found]

    assert cards(ada) == [("1", "Gold Foil", 2), ("1", "Refractor", 1), ("10", "Base", 1)]
    assert cards(ben) == [("2", "Base", 1), ("10", "Base", 1)]
    assert cards(10**9) == cards(10**30) == []


def test_columns(send):
    def shown(screen="columns"):
        return [column["key"] for column in send("GET", "", status=200)[screen] if column["shown"]]

    assert shown() == ["number", "parallel", "sku", "condition", "copies", "value", "place"]

    send("PUT", "/columns", {"columns": ["team", "sku"]})
    assert shown() == ["team", "sku"]
    send("PUT", "/columns", {"columns": []})
    assert shown() == []

    # A phone has its own.
    assert shown("phone_columns") == ["parallel", "serial", "sku", "condition", "place"]
    send("PUT", "/columns", {"screen": "phone", "columns": ["team"]})
    assert shown("phone_columns") == ["team"]
    assert shown() == []


def test_the_conditions_to_pick_from(send):
    assert [option["label"] for option in send("GET", "", status=200)["conditions"]] == [
        "Mint", "Near mint", "Excellent", "Very good", "Good", "Fair", "Poor"
    ]  # fmt: skip


@pytest.mark.parametrize("path", ["/{}/items?sort=password", "/{}/items?grade=x", "/{}/items?team=0", "/{}/items?view=x", "/owned"])
def test_a_wrong_address_is_refused(send, main, path):
    send("GET", path.format(main), status=422)


def test_a_number_too_large_for_the_database(send, main):
    send("GET", f"/{10**30}/items", status=404)
    send("DELETE", f"/{10**30}", status=404)
    send("PATCH", f"/{10**30}", {"name": "x"}, 404)
