"""What cards are worth, through the addresses the web app calls."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from catalog.models import GraderGrade
from inventory.models import Condition, Inventory, InventoryItem, InventoryValue
from inventory.rules import CONDITION_HINTS, settle_estimate
from inventory.services import save_daily_values
from pricing.models import PricePoint, PriceSource

pytestmark = pytest.mark.django_db

GOLD, REFRACTOR = ("1", "Gold Foil"), ("1", "Refractor")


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
def add(user, main, versions):
    def add(version=GOLD, inventory=main, **fields):
        return InventoryItem.objects.create(
            user=inventory.user, inventory=inventory, variant_id=versions[version], **fields
        ).pk

    return add


@pytest.fixture
def sale(call, versions):
    def sale(price, sold_on, version=GOLD, grade=None, status=204, **more):
        grade_id = grade and GraderGrade.objects.get(code=grade).pk
        body = {"version_id": versions[version], "price": price, "sold_on": sold_on, "grade_id": grade_id, **more}
        return call("POST", "/sales", body, status)

    return sale


@pytest.fixture
def page(call, main):
    return lambda query="": call("GET", f"/inventory/{main.pk}/items{query}", status=200)


def estimate(call, items, value, status=204, **more):
    return call("PATCH", "/inventory/items", {"items": items, "changes": {"value_override": value, **more}}, status)


# --- which price counts ----------------------------------------------------------------


def test_an_estimate_wins_and_then_the_newest_sale(call, add, sale, page):
    item = add()
    assert (page()["value"], page()["unpriced"]) == (None, 1)

    sale("10", "2026-06-01")
    sale("30.50", "2026-06-14")
    sale("20", "2026-06-13")
    (line,) = page()["lines"]
    assert (line["value"], line["unpriced"]) == ("30.50", 0)
    assert [line["items"][0][name] for name in ("value", "valued_on", "is_estimate")] == ["30.50", "2026-06-14", False]

    # Older than the sale, and it still wins.
    estimate(call, [item], "25", value_override_on="2026-06-02")
    (line,) = page()["lines"]
    assert [line["items"][0][name] for name in ("value", "valued_on", "is_estimate")] == ["25.00", "2026-06-02", True]

    estimate(call, [item], None)
    assert page()["value"] == "30.50"
    assert InventoryItem.objects.get().value_override_on is None


def test_of_two_sales_on_one_day_the_one_saved_last_counts(add, sale, page):
    add()
    sale("10", "2026-06-14")
    sale("12", "2026-06-14")

    assert page()["value"] == "12.00"


def test_a_price_is_never_taken_from_another_version_or_grade(add, sale, page):
    add()
    sale("5", "2026-06-14", version=REFRACTOR)
    sale("500", "2026-06-14", grade="psa-10")
    assert (page()["value"], page()["unpriced"]) == (None, 1)

    add(grade=GraderGrade.objects.get(code="psa-9"))
    assert page()["value"] is None
    add(grade=GraderGrade.objects.get(code="psa-10"))
    assert (page()["value"], page()["unpriced"]) == ("500.00", 2)


def test_a_raw_sale_counts_for_every_condition(add, sale, page):
    add(condition="mint")
    add(condition="poor")
    sale("5", "2026-06-14")

    assert [line["value"] for line in page()["lines"]] == ["5.00", "5.00"]


def test_someone_elses_sale_never_counts(add, versions, other_user, page):
    add()
    PricePoint.objects.create(
        owner=other_user, variant_id=versions[GOLD], source=PriceSource.objects.get(), price=9, as_of="2026-06-14"
    )

    assert page()["value"] is None


# --- totals ----------------------------------------------------------------------------


def test_a_total_says_how_many_cards_have_no_price(call, add, page):
    today = timezone.now().date()
    add(value_override=Decimal("2.10"), value_override_on=today)
    add(value_override=Decimal("0.20"), value_override_on=today)
    add()
    add(REFRACTOR, value_override=0, value_override_on=today)
    add(REFRACTOR, value_override=99, value_override_on=today, sold_on=today)

    found = page()
    assert (found["value"], found["unpriced"]) == ("2.30", 1)
    lines = {line["version"]["name"]: (line["value"], line["unpriced"]) for line in found["lines"]}
    assert lines == {"Gold Foil": ("2.30", 1), "Refractor": ("0.00", 0)}  # worth nothing is a price too
    # The total is of the whole inventory, whatever the filters say.
    assert page("?parallel=Refractor")["value"] == "2.30"

    card = found["lines"][0]["card"]["id"]
    owned = call("GET", f"/inventory/owned?card={card}", status=200)
    assert sorted((row["copies"], row["value"], row["unpriced"]) for row in owned) == [(1, "0.00", 0), (3, "2.30", 1)]


def test_sorting_by_value(add, page):
    today = timezone.now().date()
    add(("2", "Base"))
    add(GOLD, value_override=5, value_override_on=today)
    add(REFRACTOR, value_override=3, value_override_on=today)
    add(REFRACTOR, value_override=4, value_override_on=today)

    assert [line["value"] for line in page("?sort=value")["lines"]] == ["5.00", "7.00", None]
    assert [line["value"] for line in page("?sort=-value")["lines"]] == ["7.00", "5.00", None]


def test_your_copies_of_a_card_in_every_inventory(call, user, add):
    add()
    add(inventory=Inventory.objects.create(user=user, name="For sale"))
    add(("2", "Base"))
    card = InventoryItem.objects.first().variant.card_id

    lines = call("GET", f"/inventory/lines?card={card}", status=200)

    assert [(line["copies"], line["version"]["name"]) for line in lines] == [(1, "Gold Foil")] * 2
    assert len({line["inventory_id"] for line in lines}) == 2


# --- estimates -------------------------------------------------------------------------


def test_what_an_estimate_cannot_be(call, add):
    item = add()
    for wrong in ("-1", "1.005", "x", "NaN", "99999999999"):
        estimate(call, [item], wrong, status=422)
    later = (timezone.now() + timedelta(days=3)).date().isoformat()
    assert "hasn’t come" in estimate(call, [item], "5", status=409, value_override_on=later)["detail"]
    assert InventoryItem.objects.get().value_override is None


def test_several_copies_can_get_a_value_as_they_are_added(call, main, versions, page):
    body = {"version_id": versions[GOLD], "copies": [{}, {}], "value_override": "1.25"}
    call("POST", f"/inventory/{main.pk}/items", body, 201)

    assert page()["value"] == "2.50"


def test_an_estimate_always_has_a_day():
    today, before = date(2026, 6, 14), date(2026, 6, 1)
    assert settle_estimate({"value_override": 5}, today) == {"value_override": 5, "value_override_on": today}
    assert settle_estimate({"value_override": 5, "value_override_on": before}, today)["value_override_on"] == before
    assert settle_estimate({"value_override": None, "value_override_on": before}, today)["value_override_on"] is None
    assert settle_estimate({"value_override_on": before, "notes": "x"}, today) == {"notes": "x"}


def test_every_condition_says_what_it_means():
    assert set(CONDITION_HINTS) == set(Condition.values)


# --- saved sales -----------------------------------------------------------------------


def test_saving_and_removing_sales(call, add, sale):
    add()
    card = InventoryItem.objects.get().variant.card_id
    sale("30", "2026-06-14", url=" https://www.ebay.com/itm/1 ")
    sale("99.99", "2026-06-15", version=REFRACTOR, grade="psa-9", url="")

    graded, raw = call("GET", f"/sales?card={card}", status=200)
    assert (graded["price"], graded["grade"]["name"], graded["url"], graded["site"]) == ("99.99", "PSA 9", None, None)
    assert (raw["price"], raw["grade"], raw["sold_on"], raw["site"]) == ("30.00", None, "2026-06-14", "eBay")

    call("DELETE", f"/sales/{raw['id']}")
    assert [row["id"] for row in call("GET", f"/sales?card={card}", status=200)] == [graded["id"]]


def test_what_cannot_be_saved_as_a_sale(call, sale):
    later = (timezone.now() + timedelta(days=3)).date().isoformat()
    sale("5", later, status=409)
    sale("5", "2026-06-14", grade_id=999, status=409)
    sale("5", "2026-06-14", version_id=10**9, status=404)
    sale("5", "2026-06-14", url="javascript:alert(1)", status=422)
    assert not PricePoint.objects.exists()


# --- every night -----------------------------------------------------------------------


def test_the_nightly_total(call, user, other_user, add, sale, main, capsys):
    today = timezone.now().date()
    sale("5", "2026-06-14")
    item = add()
    add(REFRACTOR)
    Inventory.objects.create(user=user, name="Empty")
    theirs = Inventory.objects.create(user=other_user, name="Theirs")
    add(inventory=theirs)  # the same card, but its owner saved no sale

    call_command("daily_values")
    estimate(call, [item], "8")
    call_command("daily_values")

    assert "Saved the value of 2 inventories" in capsys.readouterr().out
    rows = InventoryValue.objects.order_by("pk").values_list(
        "inventory", "as_of", "market_value", "priced_items", "unpriced_items"
    )
    assert list(rows) == [(main.pk, today, 8, 1, 1), (theirs.pk, today, 0, 0, 1)]


def test_the_nightly_total_is_two_queries_however_many_cards(user, add):
    add()
    for number in range(5):
        add(inventory=Inventory.objects.create(user=user, name=str(number)))

    with CaptureQueriesContext(connection) as queries:
        save_daily_values(timezone.now().date())

    assert len([query for query in queries if "SAVEPOINT" not in query["sql"]]) == 2


def test_the_chart_leaves_out_nights_without_a_price(call, main):
    today = timezone.now().date()
    for days, value, priced in ((400, 1, 1), (2, 0, 0), (1, 7, 1), (0, 8, 1)):
        InventoryValue.objects.create(
            inventory=main, as_of=today - timedelta(days), market_value=value, cost_basis=0,
            priced_items=priced, unpriced_items=3,
        )  # fmt: skip

    assert call("GET", f"/inventory/{main.pk}/values", status=200) == [
        {"day": (today - timedelta(1)).isoformat(), "value": "7.00", "unpriced": 3},
        {"day": today.isoformat(), "value": "8.00", "unpriced": 3},
    ]
