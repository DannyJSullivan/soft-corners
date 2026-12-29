"""What cards cost, and what they sold for, through the addresses the web app calls."""

import threading
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import COUNT_GRADING_FEES
from accounts.services import save_preference
from catalog.models import GraderGrade
from inventory import services
from inventory.models import Inventory, InventoryItem, InventoryValue, Purchase
from inventory.rules import shares, split
from inventory.services import save_daily_values

pytestmark = pytest.mark.django_db

GOLD, REFRACTOR, OTHER = ("1", "Gold Foil"), ("1", "Refractor"), ("2", "Gold Foil")
LOT = {"purchased_on": "2026-06-14", "source": "eBay", "total_cost": "100"}


@pytest.fixture
def call(client, user):
    client.force_login(user)

    def call(method, path, body=None, status=204):
        body = "" if body is None else client._encode_json(body, "application/json")
        response = client.generic(method, f"/api{path}", body, content_type="application/json")
        assert response.status_code == status, response.content
        return response.json() if response.content else None

    return call


@pytest.fixture
def main(user):
    return Inventory.objects.create(user=user, name="Main")


@pytest.fixture
def add(call, main, versions):
    """Adds copies, and gives the IDs of all cards so far."""

    def add(version=GOLD, copies=1, status=204, **shared):
        body = {"version_id": versions[version], "copies": [{}] * copies, **shared}
        call("POST", f"/inventory/{main.pk}/items", body, status)
        return list(InventoryItem.objects.order_by("pk").values_list("pk", flat=True))

    return add


@pytest.fixture
def lot(add):
    """A $100 lot of three different cards, added one at a time."""
    add(GOLD, purchase=LOT)
    purchase = Purchase.objects.get().pk
    add(REFRACTOR, purchase=purchase)
    return purchase, add(OTHER, purchase=purchase)


@pytest.fixture
def page(call, main):
    return lambda query="": call("GET", f"/inventory/{main.pk}/items{query}", status=200)


def edit(call, items, status=204, **changes):
    return call("PATCH", "/inventory/items", {"items": items, "changes": changes}, status)


def sell(call, items, price="30", costs=None, sold_on="2026-07-01", status=204):
    sales = [{"items": items, "price": price, "costs": costs}]
    return call("POST", "/inventory/items/sell", {"sold_on": sold_on, "sales": sales}, status)


def type_shares(call, purchase, status=204, **more):
    shares = [{"item_id": item, "share": share} for item, share in more.pop("shares", {}).items()]
    return call("PATCH", f"/inventory/purchases/{purchase}", {"shares": shares, **more}, status)


def costs():
    return [price and str(price) for price in InventoryItem.objects.order_by("pk").values_list("purchase_price", flat=True)]


def not_yet():
    return str(timezone.now().date() + timedelta(days=3))


# --- the rules -------------------------------------------------------------------------


@pytest.mark.parametrize("amount", ["0", "0.01", "0.02", "10", "99.99", "100", "9999999999.99"])
@pytest.mark.parametrize("ways", [1, 2, 3, 7, 100])
def test_a_split_adds_up_to_the_cent(amount, ways):
    parts = split(Decimal(amount), ways)

    assert (len(parts), sum(parts)) == (ways, Decimal(amount))
    assert max(parts) - min(parts) <= Decimal("0.01")


def test_typed_shares_stay_and_the_rest_is_split():
    typed = [None, Decimal("50"), None, None]

    assert shares(Decimal(100), typed) == [Decimal("16.67"), 50, Decimal("16.67"), Decimal("16.66")]
    assert shares(Decimal(50), typed) == [0, 50, 0, 0]
    assert shares(None, typed) == typed
    assert shares(Decimal(100), [Decimal(30), Decimal(20)]) == [30, 20]


# --- lots ------------------------------------------------------------------------------


def test_a_100_dollar_lot_of_three_adds_up_to_exactly_100(call, lot, page):
    purchase, items = lot

    assert costs() == ["33.34", "33.33", "33.33"]
    found = call("GET", f"/inventory/purchases/{purchase}", status=200)
    assert (found["total_cost"], found["not_given"]) == ("100.00", "0.00")
    assert [(card["item_id"], card["share"], card["is_typed"]) for card in found["cards"]] == [
        (item, share, False) for item, share in zip(items, costs(), strict=True)
    ]
    whole = page()
    assert (whole["paid"], whole["without_cost"], whole["unpriced"]) == ("100.00", 0, 3)
    bought = whole["lines"][0]["items"][0]["purchase"]
    assert bought == {"id": purchase, "purchased_on": "2026-06-14", "source": "eBay", "total_cost": "100.00", "cards": 3}


def test_copies_added_together_split_what_was_paid(add, page):
    add(GOLD, 3, purchase={"total_cost": "10"})

    assert costs() == ["3.34", "3.33", "3.33"]
    (line,) = page()["lines"]
    assert (line["copies"], line["paid"], line["without_cost"]) == (3, "10.00", 0)


def test_a_typed_share_stays_when_the_lot_changes(call, lot, add):
    purchase, items = lot
    type_shares(call, purchase, shares={items[1]: "60"})
    assert costs() == ["20.00", "60.00", "20.00"]

    add(GOLD, purchase=purchase)
    assert costs() == ["13.34", "60.00", "13.33", "13.33"]

    type_shares(call, purchase, total_cost="120")
    assert costs() == ["20.00", "60.00", "20.00", "20.00"]

    type_shares(call, purchase, shares={items[1]: None})
    assert costs() == ["30.00"] * 4


def test_what_no_card_has_is_shown(call, lot):
    purchase, items = lot

    type_shares(call, purchase, shares=dict(zip(items, ("10", "20", "30.50"), strict=True)))

    assert call("GET", f"/inventory/purchases/{purchase}", status=200)["not_given"] == "39.50"


def test_shares_are_never_more_than_was_paid(call, lot):
    purchase, items = lot

    refused = type_shares(call, purchase, 409, shares={items[0]: "60", items[1]: "40.01"}, source="No")
    assert refused["detail"] == "The shares you typed add up to more than you paid."
    type_shares(call, purchase, shares={items[0]: "60"})
    type_shares(call, purchase, 409, total_cost="59.99")

    assert costs() == ["60.00", "20.00", "20.00"]
    assert Purchase.objects.get().source == "eBay"


def test_without_a_total_only_typed_shares_are_known(call, lot, page):
    purchase, items = lot

    type_shares(call, purchase, total_cost=None, shares={items[0]: "5"})

    assert costs() == ["5.00", None, None]
    assert (page()["paid"], page()["without_cost"]) == ("5.00", 2)
    assert call("GET", f"/inventory/purchases/{purchase}", status=200)["not_given"] is None


def test_removing_cards_splits_the_lot_again_and_then_deletes_it(call, lot):
    purchase, items = lot

    call("POST", "/inventory/items/remove", {"items": items[:1]})
    assert costs() == ["50.00", "50.00"]

    call("POST", "/inventory/items/remove", {"items": items[1:]})
    assert not Purchase.objects.exists()


def test_cards_change_purchase(call, lot):
    purchase, items = lot
    type_shares(call, purchase, shares={items[0]: "40"})

    # It is in that purchase already, so its typed share stays.
    edit(call, items, purchase=purchase)
    assert costs() == ["40.00", "30.00", "30.00"]

    edit(call, items[:2], purchase={"total_cost": "9"})
    assert costs() == ["4.50", "4.50", "100.00"]

    edit(call, items, purchase=None)
    assert costs() == [None, None, None]
    assert not Purchase.objects.exists()


def test_an_empty_purchase_is_not_saved(add, call):
    items = add(purchase={"purchased_on": None, "source": " ", "total_cost": None})
    edit(call, items, purchase={})

    assert not Purchase.objects.exists()


def test_a_purchase_can_have_only_a_day(add, page):
    add(purchase={"purchased_on": "2026-06-14"})

    assert (page()["paid"], page()["without_cost"]) == (None, 1)
    assert page()["lines"][0]["items"][0]["purchase"]["purchased_on"] == "2026-06-14"


def test_a_day_that_has_not_come_is_refused(add, call, lot):
    purchase, items = lot
    add(purchase={"purchased_on": not_yet()}, status=409)
    type_shares(call, purchase, 409, purchased_on=not_yet())
    sell(call, items[:1], sold_on=not_yet(), status=409)

    assert Purchase.objects.get().purchased_on == date(2026, 6, 14)
    assert not InventoryItem.objects.filter(sold_on__isnull=False).exists()


def test_a_card_that_is_not_in_the_purchase_has_no_share(call, lot, add):
    purchase, _ = lot
    outsider = add()[-1]

    type_shares(call, purchase, 404, shares={outsider: "1"})

    assert costs() == ["33.34", "33.33", "33.33", None]


def test_purchases_to_pick_from(call, add, lot):
    add(purchase={"source": "Card show"})

    found = call("GET", "/inventory/purchases", status=200)

    assert [(purchase["source"], purchase["cards"]) for purchase in found] == [("Card show", 1), ("eBay", 3)]


@pytest.mark.django_db(transaction=True)
def test_two_changes_at_once_still_add_up(lot, add, user, main, versions):
    purchase, items = lot
    problems = []

    def run(change):
        try:
            change()
        except Exception as error:  # noqa: BLE001
            problems.append(error)
        finally:
            connection.close()

    changes = [lambda: services.remove_items(user, [items[0]])]
    changes += [lambda: services.add_copies(user, main.pk, versions[GOLD], {"purchase": purchase}, [{}])] * 5
    threads = [threading.Thread(target=run, args=[change]) for change in changes]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert problems == []
    assert sum(map(Decimal, costs())) == 100 and len(costs()) == 7


# --- grading fees ----------------------------------------------------------------------


def test_grading_fees_count_until_the_user_says_no(call, lot, page, user):
    _, items = lot
    edit(call, items[:1], grading_cost="25")
    sell(call, items[:1], "100", "10")

    def amounts():
        sold = page("?show=sold")
        save_daily_values(date(2026, 7, 2))
        return sold["lines"][0]["paid"], sold["profit"], str(InventoryValue.objects.get().cost_basis)

    assert amounts() == ("58.34", "31.66", "66.66")
    call("PUT", "/account/grading-fees", {"count": False})
    assert amounts() == ("33.34", "56.66", "66.66")
    call("PUT", "/account/grading-fees", {"count": True})
    edit(call, items[1:2], grading_cost="5")
    assert amounts() == ("58.34", "31.66", "71.66")


def test_each_users_own_choice_counts_in_the_nightly_job(add, call, other_user, versions):
    add(purchase={"total_cost": "10"}, grading_cost="25")
    theirs = Inventory.objects.create(user=other_user, name="Theirs")
    services.add_copies(
        other_user, theirs.pk, versions[GOLD], {"purchase": {"total_cost": Decimal(10)}, "grading_cost": Decimal(25)}, [{}]
    )
    save_preference(other_user, COUNT_GRADING_FEES, False)

    save_daily_values(date(2026, 7, 2))

    assert [str(row.cost_basis) for row in InventoryValue.objects.order_by("inventory")] == ["35.00", "10.00"]


def test_a_fee_alone_is_not_what_a_card_cost(add, page):
    add(grading_cost="25")

    assert (page()["paid"], page()["without_cost"]) == (None, 1)


# --- sold cards ------------------------------------------------------------------------


def test_sold_cards_stay_hidden_until_they_are_asked_for(call, lot, page, versions):
    _, items = lot
    sell(call, items[:1])

    def shown(query=""):
        return sorted(item["id"] for line in page(query)["lines"] for item in line["items"])

    assert shown() == shown("?show=owned") == items[1:]
    assert shown("?show=sold") == items[:1]
    assert shown("?show=all") == items
    assert (page()["found"], page("?show=sold")["found"], page("?show=all")["found"]) == (2, 1, 3)
    assert [option["name"] for option in page()["options"]["parallels"]] == ["Gold Foil", "Refractor"]
    assert [option["name"] for option in page("?show=sold")["options"]["parallels"]] == ["Gold Foil"]
    # The totals are the same whatever is shown.
    for query in ("", "?show=sold", "?show=all"):
        assert (page(query)["copies"], page(query)["sold"]) == (2, 1)
    assert call("GET", "/inventory", status=200)["inventories"][0]["copies"] == 2
    card = InventoryItem.objects.get(pk=items[0]).variant.card_id
    owned = call("GET", f"/inventory/owned?card={card}", status=200)
    assert [version["version_id"] for version in owned] == [versions[REFRACTOR]]
    assert [line["is_sold"] for line in call("GET", f"/inventory/lines?card={card}", status=200)] == [False, True]


def test_sold_and_unsold_copies_never_share_a_line(call, add, page):
    items = add(GOLD, 3, value_override="8", storage_location="Binder 1")
    sell(call, items[:1])

    owned, sold = sorted(page("?show=all")["lines"], key=lambda line: line["is_sold"])

    assert (owned["copies"], owned["value"], owned["place"], owned["sold_price"]) == (2, "16.00", "Binder 1", None)
    assert (sold["copies"], sold["value"], sold["unpriced"], sold["place"], sold["sold_price"]) == (1, None, 0, None, "30.00")
    assert (page()["value"], page()["unpriced"]) == ("16.00", 0)


def test_cards_sold_together_split_the_price_and_the_fees(call, add):
    items = add(GOLD, 3)

    sell(call, items, "100", "10")

    rows = InventoryItem.objects.order_by("pk").values_list("sold_price", "selling_costs")
    assert [tuple(map(str, row)) for row in rows] == [("33.34", "3.34"), ("33.33", "3.33"), ("33.33", "3.33")]


def test_copies_sold_at_their_own_prices(call, add, page):
    items = add(GOLD, 3, purchase={"total_cost": "30"})
    sales = [{"items": [item], "price": price} for item, price in zip(items, ("5", "500", "20"), strict=True)]
    sales[1]["costs"] = "50"

    call("POST", "/inventory/items/sell", {"sold_on": "2026-07-01", "sales": sales})

    (line,) = page("?show=sold")["lines"]
    assert [(i["sold_price"], i["selling_costs"], i["profit"]) for i in line["items"]] == [
        ("5.00", None, "-5.00"), ("500.00", "50.00", "440.00"), ("20.00", None, "10.00"),
    ]  # fmt: skip
    assert (line["sold_price"], line["profit"], line["without_profit"]) == ("525.00", "445.00", 0)


def test_no_profit_without_a_cost(call, add, page):
    add(GOLD, purchase={"total_cost": "10"})
    items = add(REFRACTOR)
    sell(call, items[:1], "15")
    sell(call, items[1:], "20")

    whole = page()

    assert (whole["sold"], whole["sold_price"], whole["profit"], whole["without_profit"]) == (2, "35.00", "5.00", 1)
    assert (whole["value"], whole["unpriced"], whole["paid"], whole["without_cost"]) == (None, 0, None, 0)


def test_a_sale_can_be_corrected_and_undone(call, add, page):
    items = add(value_override="8", storage_location="Binder 1")
    sell(call, items, "30", "3")
    sell(call, items, "35", sold_on="2026-07-02")
    (line,) = page("?show=sold")["lines"]
    item = line["items"][0]
    assert (item["sold_on"], item["sold_price"], item["selling_costs"]) == ("2026-07-02", "35.00", None)

    call("POST", "/inventory/items/undo-sale", {"items": items})

    (line,) = page()["lines"]
    assert (line["value"], line["place"], line["items"][0]["sold_on"]) == ("8.00", "Binder 1", None)


def test_a_card_is_sold_once(call, add):
    items = add()
    sales = [{"items": items, "price": "1"}, {"items": items, "price": "2"}]

    refused = call("POST", "/inventory/items/sell", {"sold_on": "2026-07-01", "sales": sales}, 409)

    assert refused["detail"] == "A card can only be sold once."


def test_an_inventory_with_only_sold_cards_is_not_empty(call, add, main):
    sell(call, add())

    call("DELETE", f"/inventory/{main.pk}", status=409)


@pytest.mark.parametrize("column", ["bought", "paid", "sold", "profit"])
def test_the_money_columns_sort(call, add, page, column):
    add(GOLD, purchase={"total_cost": "10", "purchased_on": "2026-06-01"})
    add(REFRACTOR, purchase={"total_cost": "20", "purchased_on": "2026-06-02"})
    items = add(OTHER)
    sell(call, items[:1], "15", sold_on="2026-07-01")
    sell(call, items[1:2], "50", sold_on="2026-07-02")
    sell(call, items[2:], "50", sold_on="2026-06-30")

    def order(sort):
        return [items.index(line["items"][0]["id"]) for line in page(f"?show=sold&sort={sort}")["lines"]]

    # What isn't known comes last either way.
    assert order(column) == ([2, 0, 1] if column == "sold" else [0, 1, 2])
    assert order(f"-{column}") == ([1, 0, 2])


def test_the_number_of_queries_does_not_grow(call, add, page, user):
    def count():
        found = []
        purchase = Purchase.objects.order_by("pk").first().pk
        for path in (f"/inventory/{main_id}/items?show=all", "/inventory/purchases", f"/inventory/purchases/{purchase}"):
            with CaptureQueriesContext(connection) as queries:
                call("GET", path, status=200)
            found.append(len(queries))
        return found

    add(GOLD, purchase=LOT)
    main_id = Inventory.objects.get().pk
    before = count()
    first = Purchase.objects.get().pk
    add(REFRACTOR, 5, purchase=first)
    for _ in range(4):
        sell(call, add(OTHER, 3, purchase=LOT)[-1:])

    assert count() == before


def test_a_big_lot_is_split_in_few_queries(add, user, main, versions):
    add(GOLD, purchase=LOT)
    purchase = Purchase.objects.get().pk

    with CaptureQueriesContext(connection) as queries:
        services.add_copies(user, main.pk, versions[GOLD], {"purchase": purchase}, [{}] * 100)

    assert len([query for query in queries if "SAVEPOINT" not in query["sql"]]) <= 11
    assert sum(map(Decimal, costs())) == 100
