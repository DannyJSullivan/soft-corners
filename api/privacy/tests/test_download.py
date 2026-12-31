"""The download of everything that is kept about a user, through the addresses the web app calls."""

import csv
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO

import pytest
from allauth.account.models import EmailAddress
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import User
from catalog.models import GraderGrade
from inventory import services
from inventory.models import Inventory, InventoryItem, InventoryValue, ItemPhoto, Purchase
from inventory.rules import csv_file
from pricing.models import PricePoint, PriceSource
from privacy import rules

pytestmark = pytest.mark.django_db

DOWNLOAD, LINKS = "/api/privacy/download", "/api/privacy/download/photos"

ONLY_INSIDE = "a number that only the database uses"
WHOSE = "the user, whose download it is"
# What the download leaves out, and why.
WHOLE_TABLES = {
    "django_admin_log": "what an admin did, and it names nobody else",
    "account_emailconfirmation": "keys that confirm an email address. The address itself is there.",
}
EXCEPTIONS = {
    "app_user": {
        "id": ONLY_INSIDE,
        "password": "scrambled, and only good for guessing it",
        "is_active": "always true for someone who can sign in",
    },
    "account_emailaddress": {"id": ONLY_INSIDE, "user_id": WHOSE},
    "inventory": {"id": ONLY_INSIDE, "user_id": WHOSE},
    "purchase": {"id": ONLY_INSIDE, "user_id": WHOSE, "notes": "nothing fills it yet"},
    "inventory_item": {"id": ONLY_INSIDE, "user_id": WHOSE, "custom_name": "nothing fills it until #40"},
    "item_photo": {
        "storage_key": "where we keep the file. The photo itself is there.",
        "size": "the bytes of the file and its small copy",
        "sort_order": "nothing fills it",
    },
    "inventory_value": {"id": ONLY_INSIDE},
    "price_point": {
        "id": ONLY_INSIDE,
        "owner_id": WHOSE,
        "source_id": "always “manual” for a sale that a user saved",
        "sample_size": "only for prices from elsewhere",
    },
}
# These columns are there in other words. For a yes or no it is the name, because every yes looks the same.
IN_WORDS = {
    "inventory_id": lambda row: row.inventory.name,
    "variant_id": lambda row: row.variant.parallel.name,
    "grade_id": lambda row: row.grade.label,
    "purchase_id": lambda row: row.purchase.permanent_id,
    "item_id": lambda row: row.item.permanent_id,
    "verified": lambda row: f'"verified": {json.dumps(row.verified)}',
    "primary": lambda row: f'"primary": {json.dumps(row.primary)}',
    "purchase_price_typed": lambda row: "Share typed",
    "side": lambda row: "close-up" if row.side == "other" else row.side,
}


@pytest.fixture
def mine(user, versions, client):
    """A value in every column that has something of a user, each different from every other one."""

    def dated(row, number):
        type(row).objects.filter(pk=row.pk).update(created_at=datetime(2026, 1, number, 3, 4, number, tzinfo=UTC))

    User.objects.filter(pk=user.pk).update(
        last_login=datetime(2026, 2, 1, tzinfo=UTC), preferences={"theme": "light"}, currency="CAD"
    )
    dated(user, 1)
    EmailAddress.objects.create(user=user, email="second@example.com", primary=True, verified=True)
    main, empty = (Inventory.objects.create(user=user, name=name) for name in ("Main bóx", "Nothing yet"))
    dated(main, 2)
    dated(empty, 3)
    purchase = Purchase.objects.create(
        user=user, purchased_on=date(2026, 3, 1), source="Card show", total_cost=Decimal("61.01")
    )
    dated(purchase, 4)
    grade = GraderGrade.objects.get(code="bgs-10-black")
    slab = InventoryItem.objects.create(
        user=user, inventory=main, variant_id=versions["1", "Gold Foil"], serial_number=90210, sku="0099",
        grade=grade, cert_number="0012345678", grading_cost=Decimal("24.02"), purchase=purchase,
        purchase_price=Decimal("51.03"), purchase_price_typed=True, sold_on=date(2026, 4, 1),
        sold_price=Decimal("92.04"), selling_costs=Decimal("7.05"), value_override=Decimal("83.06"),
        value_override_on=date(2026, 3, 9), storage_location="Shoebox", notes="Soft corner",
    )  # fmt: skip
    raw = InventoryItem.objects.create(
        user=user, inventory=main, variant_id=versions["2", "Refractor"], condition="very_good"
    )
    dated(slab, 5)
    dated(raw, 6)
    for number, side in enumerate(("other", "front", "other", "back"), 7):
        dated(ItemPhoto.objects.create(item=slab, side=side, storage_key=f"photos/x/{number}", size=1000), number)
    InventoryValue.objects.create(
        inventory=main, as_of=date(2020, 5, 1), market_value=Decimal("71.07"), cost_basis=Decimal("62.08"),
        priced_items=4411, unpriced_items=5522,
    )  # fmt: skip
    PricePoint.objects.create(
        owner=user, variant_id=versions["10", "Gold Foil"], grade=grade, as_of=date(2026, 6, 1),
        source=PriceSource.objects.get(code="manual"), price=Decimal("43.09"), currency="EUR",
        source_url="https://example.com/sale/1",
    )  # fmt: skip
    user.refresh_from_db()
    client.force_login(user)
    # Signing in changes the day of the last time.
    user.refresh_from_db()
    return user


def get(client):
    answer = client.get(DOWNLOAD)
    assert answer.status_code == 200, answer.content
    return answer.json()


def texts(download):
    return {file["name"]: file["text"] for file in download["files"]}


def table(text):
    assert text.startswith("\ufeff")
    return list(csv.DictReader(StringIO(text.removeprefix("\ufeff"), newline="")))


def written(value):
    """How the download could write a value."""
    if isinstance(value, datetime):
        return {f"{value:%Y-%m-%d %H:%M:%S}", value.isoformat(), value.isoformat().replace("+00:00", "Z")}
    if isinstance(value, dict):
        return {f'"{key}": "{each}"' for key, each in value.items()}
    if isinstance(value, Decimal):
        return {f"{value:.2f}"}
    return {str(value), str(value).replace("_", " ").capitalize()}


def test_every_column_is_in_the_download_or_an_exception(mine, tables, client):
    """A new column with something of a user fails here until the download has it, or EXCEPTIONS says why not."""
    download = get(client)
    files = texts(download)
    del files["read-me.txt"]  # it has words of its own
    everything = "\n".join([*files.values(), json.dumps(download["parts"])])

    missing = []
    for model in tables:
        name = model._meta.db_table
        if name in WHOLE_TABLES:
            continue
        rows = list(model._default_manager.all())
        for field in model._meta.concrete_fields:
            if field.column in EXCEPTIONS.get(name, {}):
                continue
            to_text = IN_WORDS.get(field.column, lambda row, field=field: getattr(row, field.attname))
            values = [to_text(row) for row in rows if getattr(row, field.attname) is not None]
            # A column without a value in `mine` can't show that it is there.
            if not values or not all(any(text in everything for text in written(value)) for value in values):
                missing.append(f"{name}.{field.column}")
    assert missing == []


def test_every_exception_is_about_something(tables):
    columns = {model._meta.db_table: {field.column for field in model._meta.concrete_fields} for model in tables}

    assert WHOLE_TABLES.keys() | EXCEPTIONS.keys() == columns.keys()
    assert {name: set(left_out) - columns[name] for name, left_out in EXCEPTIONS.items()} == {
        name: set() for name in EXCEPTIONS
    }


def test_what_each_file_says(mine, client):
    files = texts(get(client))

    assert list(files) == [
        "read-me.txt", "cards.csv", "saved-sales.csv", "daily-values.csv", "inventories.csv", "dates-added.csv",
        "account.json",
    ]  # fmt: skip
    assert all(name in files["read-me.txt"] for name in files if name != "read-me.txt")
    assert files["cards.csv"] == client.get("/api/inventory/export").content.decode()
    assert table(files["saved-sales.csv"]) == [
        {
            "Release": "2026 Brand Series 1", "Set": "Base Set", "Card number": '="10"', "Variation": "",
            "Parallel": "Gold Foil", "Player": "Ben Sampler, Ada Exámple", "Grading company": "BGS",
            "Grade": "10 Black Label", "Sold for": "43.09", "Currency": "EUR", "Sold on": "2026-06-01",
            "Link": "https://example.com/sale/1",
        }
    ]  # fmt: skip
    # Older than the chart goes back.
    assert table(files["daily-values.csv"]) == [
        {
            "Inventory": "Main bóx", "Day": "2020-05-01", "Value": "71.07", "Cost": "62.08",
            "Cards with a price": "4411", "Cards without a price": "5522",
        }
    ]  # fmt: skip
    assert table(files["inventories.csv"]) == [
        {"Inventory": "Main bóx", "Cards": "2", "Added (UTC)": "2026-01-02 03:04:02"},
        {"Inventory": "Nothing yet", "Cards": "0", "Added (UTC)": "2026-01-03 03:04:03"},
    ]
    dates = table(files["dates-added.csv"])
    assert [(row["Card or purchase"], row["Added (UTC)"]) for row in dates] == [
        ("Card", "2026-01-05 03:04:05"), ("Card", "2026-01-06 03:04:06"), ("Purchase", "2026-01-04 03:04:04"),
    ]  # fmt: skip
    cards = table(files["cards.csv"])
    assert [row["ID"] for row in dates] == [*(card["Card ID"] for card in cards), cards[0]["Purchase ID"]]
    account = json.loads(files["account.json"])
    assert account["email_addresses"] == [{"email": "second@example.com", "verified": True, "primary": True}]
    assert mine.password not in "".join(files.values())


def test_photos_are_named_by_card(mine, client):
    card = InventoryItem.objects.exclude(grade=None).get().permanent_id

    [part] = get(client)["parts"]

    assert [photo["name"] for photo in part["photos"]] == [
        f"photos/{card}-{end}.jpg" for end in ("close-up-1", "front", "close-up-2", "back")
    ]
    assert part["bytes"] == 4000


def test_links_to_photos_are_only_for_their_owner(mine, other_user, client):
    ids = [photo["id"] for part in get(client)["parts"] for photo in part["photos"]]

    links = client.get(LINKS, {"photo": [*ids, 10**9]}).json()
    client.force_login(other_user)
    theirs = client.get(LINKS, {"photo": ids}).json()

    assert [link["id"] for link in links] == ids
    assert links[0]["url"] == "https://store.example/photos/x/7.jpg?view"
    assert theirs == []


def test_only_the_users_own(mine, other_user, client):
    client.force_login(other_user)

    download = get(client)

    files = texts(download)
    assert [len(table(text)) for name, text in files.items() if name.endswith(".csv")] == [0] * 5
    assert download["parts"] == [{"photos": [], "bytes": 0}]
    assert "someone-else" in files["account.json"] and "second@example.com" not in files["account.json"]


def test_a_site_without_a_photo_store(mine, client, monkeypatch):
    monkeypatch.setattr("config.photos.photo_store", lambda: None)

    assert get(client)["files"]
    assert client.get(LINKS, {"photo": [1]}).status_code == 409


def test_photos_are_split_into_parts(mine, client, monkeypatch):
    monkeypatch.setattr(rules, "PART_BYTES", 2500)

    parts = get(client)["parts"]

    assert [(len(part["photos"]), part["bytes"]) for part in parts] == [(2, 2000), (2, 2000)]
    assert len({photo["id"] for part in parts for photo in part["photos"]}) == 4


@pytest.mark.parametrize(
    ("sizes", "parts"),
    [([], [0]), ([9], [1]), ([5, 5], [2]), ([5, 6], [1, 1]), ([99, 1, 99], [1, 1, 1]), ([4, 4, 4, 4, 4], [2, 2, 1])],
)
def test_how_many_photos_a_part_has(sizes, parts, monkeypatch):
    monkeypatch.setattr(rules, "PART_BYTES", 10)

    assert rules.split_photos(sizes) == parts


@pytest.mark.parametrize("limit", ["rows", "bytes"])
def test_a_large_collection_can_be_imported_again(user, other_user, versions, client, monkeypatch, limit):
    """Each file fits, and an even share is still an even share."""
    inventory = Inventory.objects.create(user=user, name="Main")
    gold = versions["1", "Refractor"]
    for total in (Decimal(10), Decimal(20)):
        services.add_copies(user, inventory.pk, gold, {"purchase": {"total_cost": total}}, [{}, {}, {}])
        services.add_copies(user, inventory.pk, gold, {}, [{}])
    # The last card of the first lot was added after everything else.
    lot = Purchase.objects.order_by("pk").first().pk
    services.add_copies(user, inventory.pk, gold, {"purchase": lot, "notes": "é" * 500}, [{}])
    if limit == "rows":
        monkeypatch.setattr(csv_file, "MOST_ROWS", 5)
    else:
        monkeypatch.setattr(csv_file, "MOST_BYTES", 2300)
    client.force_login(user)

    files = {name: text for name, text in texts(get(client)).items() if name.startswith("cards")}

    assert list(files) == [f"cards-{n}.csv" for n in range(1, len(files) + 1)] and len(files) > 1
    client.force_login(other_user)
    for text in files.values():
        answer = client.post("/api/inventory/import", {"file": SimpleUploadedFile("cards.csv", text.encode())})
        assert answer.status_code == 200 and not answer.json()["problems"], answer.content
    assert details(other_user) == details(user)


def details(owner):
    fields = ("permanent_id", "purchase__permanent_id", "purchase__total_cost", "purchase_price", "purchase_price_typed")
    return set(InventoryItem.objects.filter(user=owner).values_list(*fields))


def test_a_lot_that_is_larger_than_a_file(monkeypatch):
    monkeypatch.setattr(csv_file, "MOST_ROWS", 2)
    cards = [{"purchase_id": None, "sku": "a"}, *({"purchase_id": 1, "sku": sku} for sku in "bcd")]

    files = csv_file.write_files(cards)

    assert [[row["SKU"] for row in table(file)] for file in files] == [['="a"', '="b"'], ['="c"', '="d"']]


def test_the_number_of_queries_does_not_grow(mine, versions, client):
    def queries():
        with CaptureQueriesContext(connection) as context:
            get(client)
        return len(context)

    before = queries()
    main = Inventory.objects.get(name="Main bóx")
    for version in versions.values():
        for item in services.add_copies(mine, main.pk, version, {"purchase": {"total_cost": 5}}, [{}, {}]):
            ItemPhoto.objects.create(item_id=item, side="front", storage_key=f"photos/y/{item}", size=9)
        PricePoint.objects.create(
            owner=mine, variant_id=version, source=PriceSource.objects.get(code="manual"), price=5, as_of="2026-06-14"
        )

    assert queries() == before <= 20
