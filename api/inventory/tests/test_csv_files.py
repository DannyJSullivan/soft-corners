"""Everything as a CSV file and back, through the addresses the web app calls."""

import csv
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.models import Sum
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from catalog.models import GraderGrade
from inventory import services
from inventory.models import Inventory, InventoryItem, Purchase
from inventory.ports import CardSale
from inventory.rules import csv_file
from inventory.rules.csv_file import FILE_COLUMNS, read_file, write_file
from shared.errors import Refused

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 29, tzinfo=UTC)
GOLD, REFRACTOR, OTHER = ("1", "Gold Foil"), ("1", "Refractor"), ("2", "Gold Foil")
ROW = {"Inventory": "Main", "Release": "2026 Brand Series 1", "Set": "Base Set", "Card number": "1"}


@pytest.fixture
def send(client, user, versions):
    """Previews a file and then imports it, which must say the same. Gives that answer."""
    client.force_login(user)

    def send(text, status=200):
        body = text if isinstance(text, bytes) else text.encode()
        answers = [
            client.post(f"/api/inventory/{address}", {"file": SimpleUploadedFile("cards.csv", body)})
            for address in ("import/preview", "import")
        ]
        assert [answer.status_code for answer in answers] == [status, status], answers[1].content
        assert answers[0].json() == answers[1].json()
        return answers[1].json()

    return send


@pytest.fixture
def export(client, user):
    def export():
        client.force_login(user)
        response = client.get("/api/inventory/export")
        assert response.status_code == 200
        assert response["Content-Type"] == "text/csv; charset=utf-8"
        return response.content.decode()

    return export


@pytest.fixture
def collection(user, versions):
    """Two inventories with every kind of detail, and texts that a spreadsheet or a CSV file could spoil."""
    main, sale = (Inventory.objects.create(user=user, name=name) for name in ("Main", "=For sale, 2-3"))

    def add(version, copies, inventory=main, **shared):
        return services.add_copies(user, inventory.pk, versions[version], shared, copies)

    def grade(code):
        return GraderGrade.objects.get(code=code).pk

    lot = {"purchased_on": date(2026, 6, 14), "source": 'Joe\'s "Cards", Ohio', "total_cost": Decimal(100)}
    first = add(GOLD, [{"sku": "0012", "serial_number": 7}, {"sku": "3-2"}, {}], purchase=lot, condition="near_mint")
    purchase = InventoryItem.objects.get(pk=first[0]).purchase_id
    services.update_purchase(user, purchase, {}, {first[1]: Decimal("33.33")})  # typed, and an even split too
    add(REFRACTOR, [{"cert_number": "0012345678"}], sale, purchase=purchase, grade_id=grade("bgs-10-black"),
        grading_cost=Decimal("24.99"))  # fmt: skip
    add(OTHER, [{}], value_override=Decimal("1234.50"), value_override_on=NOW.date(), storage_location="3-2",
        notes='- soft corner, "top left"\n- scratch ' + "é" * 300)  # fmt: skip
    add(OTHER, [{}], purchase={"total_cost": Decimal(0)}, notes='="0012"')
    sold = add(REFRACTOR, [{}, {}], sale, purchase={"source": "Card show"})
    services.sell_items(user, NOW.date(), [CardSale(sold, Decimal("9.99"), Decimal("1.01"))])
    return main


LEFT_OUT = {"id", "user", "inventory", "purchase", "created_at"}  # what an ID or a time in this database says


def everything(user):
    """What the user's cards say, without the IDs that this database gave them."""
    items = InventoryItem.objects.filter(user=user).select_related("inventory", "purchase").order_by("pk")
    fields = [field for field in InventoryItem._meta.concrete_fields if field.name not in LEFT_OUT]
    bought = [field for field in Purchase._meta.concrete_fields if field.name not in LEFT_OUT]
    return [
        (item.inventory.name, *(getattr(item, field.attname) for field in fields))
        + (item.purchase and tuple(getattr(item.purchase, field.attname) for field in bought),)
        for item in items
    ]


def in_any_order(cards):
    """The cards without their even shares of the $100 lot. Another order gives the cent left over to another card."""
    even = (Decimal("22.22"), Decimal("22.23"))
    return sorted(str([value for value in card if value not in even]) for card in cards)


def start_over(user):
    InventoryItem.objects.filter(user=user).delete()
    Purchase.objects.filter(user=user).delete()
    Inventory.objects.filter(user=user).delete()


def as_dicts(text):
    return list(csv.DictReader(StringIO(text.removeprefix("\ufeff"), newline="")))


def as_file(*rows, separator=","):
    titles = list(dict.fromkeys(title for row in rows for title in row))
    file = StringIO(newline="")
    writer = csv.DictWriter(file, titles, delimiter=separator)
    writer.writeheader()
    writer.writerows(rows)
    return file.getvalue()


def problems(answer):
    return [(problem["row"], problem["text"]) for problem in answer["problems"]]


# --- there and back --------------------------------------------------------------------


def test_nothing_is_lost(user, collection, export, send):
    before, file = everything(user), export()
    start_over(user)

    answer = send(file)

    assert (answer["adds"], answer["already_here"], answer["problem_count"], answer["warning_count"]) == (8, 0, 0, 0)
    assert answer["inventories"] == [
        {"name": "Main", "cards": 5, "is_new": True}, {"name": "=For sale, 2-3", "cards": 3, "is_new": True}
    ]  # fmt: skip
    assert answer["notes"] == []
    assert everything(user) == before
    assert Purchase.objects.count() == 3
    assert export() == file


def test_the_second_time_adds_nothing(user, collection, export, send):
    before, file = everything(user), export()

    assert send(file)["already_here"] == 8

    start_over(user)
    send(file)
    answer = send(file)
    assert (answer["adds"], answer["already_here"], answer["inventories"]) == (0, 8, [])
    assert everything(user) == before


def test_cards_that_are_here_stay_as_they_are(user, collection, export, send):
    file = export()
    InventoryItem.objects.update(notes="Changed since")
    before = everything(user)

    send(file)

    assert everything(user) == before


def test_a_removed_card_joins_its_purchase_again(user, collection, export, send):
    before, file = everything(user), export()
    services.remove_items(user, [InventoryItem.objects.order_by("pk").first().pk])
    assert everything(user) != before

    assert send(file)["adds"] == 1

    assert in_any_order(everything(user)) == in_any_order(before)


def test_someone_elses_file_adds_copies(user, other_user, collection, export, client):
    before, file = everything(user), export()
    client.force_login(other_user)

    response = client.post("/api/inventory/import", {"file": SimpleUploadedFile("cards.csv", file.encode())})

    assert response.json()["adds"] == 8
    assert everything(user) == everything(other_user) == before


def test_a_spreadsheet_can_save_the_file_again(user, collection, export, send):
    """What Excel writes after opening it: values instead of formulas, and its own days and amounts."""
    # A saved file can't show whether someone typed this one or it was ours.
    InventoryItem.objects.filter(notes='="0012"').update(notes="=0012")
    before = in_any_order(everything(user))
    rows = as_dicts(export())
    for row in rows:
        for title, cell in row.items():
            row[title] = csv_file._kept(cell)
            if title in ("Bought on", "Estimated on", "Sold on") and cell:
                day = date.fromisoformat(cell)
                row[title] = f"{day.month}/{day.day}/{day.year}"
            elif title == "Your estimate" and cell:
                row[title] = "$1,234.50"
    start_over(user)

    answer = send(as_file(*reversed(rows), separator=";"))

    assert (answer["adds"], answer["problem_count"]) == (8, 0)
    assert answer["notes"] == ["Days such as 6/14/2026 are read as month, day and year."]
    assert in_any_order(everything(user)) == before
    assert Purchase.objects.annotate(given=Sum("inventoryitem__purchase_price")).filter(given=100).count() == 1


def test_every_field_is_in_the_file():
    """A new column of either table fails this, until it is in the file or on this list."""
    not_in_file = {"id", "user", "created_at", "custom_name"}  # nothing can fill in a custom name yet
    renamed = {"variant": "release", "purchase": "purchase_id"}
    item = {renamed.get(field.name, field.name) for field in InventoryItem._meta.concrete_fields}
    purchase = {field.name for field in Purchase._meta.concrete_fields}

    assert item - not_in_file <= set(FILE_COLUMNS)
    assert purchase - {"id", "user", "created_at", "permanent_id", "notes"} <= set(FILE_COLUMNS)  # nor in its notes


# --- cells -----------------------------------------------------------------------------


def test_numbers_keep_their_zeros_in_a_spreadsheet(collection, export):
    rows = as_dicts(export())

    assert rows[0]["SKU"] == '="0012"'
    assert rows[1]["SKU"] == '="3-2"'
    assert rows[3]["Slab number"] == '="0012345678"'
    assert rows[4]["Kept in"] == '="3-2"'
    assert rows[4]["Notes"].startswith('="- soft corner, ""top left""\n')
    assert '"&"' in rows[4]["Notes"]  # Excel takes at most 255 characters at a time


@pytest.mark.parametrize(
    "text",
    ["=1+1", "@me", "-", "0012", "3-2", "1/2", "Mar 5", "1e5", "10:30 pm", "10", "9.5", "9.50", "Box 3", '"', '="a"',
     '="a"&"b"', "a,b;c\td", "TRUE", "'12", "x" * 600, "-" + '"' * 600, "mar" * 600 + "é1", "one\ntwo"],
)  # fmt: skip
def test_any_text_comes_back_the_same(text):
    file = write_file([{**dict.fromkeys(FILE_COLUMNS, "a"), **dict.fromkeys(FILE_COLUMNS), "notes": text}])

    (row,) = read_file(file.encode(), NOW).rows

    assert row.card["notes"] == text


def test_only_what_a_spreadsheet_would_change_is_a_formula():
    written = [csv_file._write_text(text) for text in ("0012", "3-2", "Mar 5", "=x", "Box 3", "9.5", "10", "Marlins 7")]

    assert written == ['="0012"', '="3-2"', '="Mar 5"', '="=x"', "Box 3", "9.5", "10", "Marlins 7"]


# --- files that people write -----------------------------------------------------------


def test_a_file_written_by_hand(user, send):
    full = {
        "PARALLEL": "gold foil", "Condition": "Near Mint", "Share of purchase": "$12.50", "Bought on": "6/14/26",
        "Color": "Gold",
    }  # fmt: skip
    file = as_file({**ROW, **full}, {**ROW, **full}, {**ROW, "Card number": "2"}, {})

    answer = send(file)

    assert (answer["adds"], answer["problem_count"]) == (3, 0)
    assert answer["notes"][0] == "These columns aren’t read: Color."
    gold, copy, base = InventoryItem.objects.order_by("pk").select_related("purchase", "variant__parallel")
    assert (gold.variant.parallel.name, gold.condition, gold.purchase_price) == ("Gold Foil", "near_mint", Decimal("12.5"))
    assert (str(gold.purchase.purchased_on), gold.purchase.total_cost) == ("2026-06-14", Decimal("12.5"))
    assert not gold.purchase_price_typed and gold.purchase_id != copy.purchase_id
    assert (base.variant.parallel.name, base.purchase) == ("Base", None)

    # The same file again, and then with one more copy.
    assert send(file)["already_here"] == 3
    answer = send(as_file(*[{**ROW, **full}] * 3))
    assert (answer["adds"], answer["already_here"]) == (1, 2)


def test_rows_that_do_not_match_are_listed_and_the_rest_is_added(user, send):
    rows = [
        ROW,
        {**ROW, "Release": "2027 Brand"},
        {**ROW, "Set": "Insert"},
        {**ROW, "Card number": "900", "Player": "Ada"},
        {**ROW, "Parallel": "Goldish"},
        {**ROW, "Set": ""},
        {**ROW, "Variation": "Bat down"},
    ]

    answer = send(as_file(*rows))

    assert (answer["adds"], answer["problem_count"]) == (1, 6)
    assert problems(answer) == [
        (3, "The catalog has no release called “2027 Brand”."),
        (4, "2026 Brand Series 1 has no set called “Insert”."),
        (5, "Base Set has no card number 900."),
        (6, "Card 1 has no parallel called “Goldish”."),
        (7, "Set is empty."),
        (8, "Base Set has no card number 1 with the variation “Bat down”."),
    ]
    assert answer["problems"][2]["card"] == "900 Base, Ada"

    rows[3]["Card number"] = "10"
    answer = send(as_file(*rows))
    assert (answer["adds"], answer["already_here"], answer["problem_count"]) == (1, 1, 5)


@pytest.mark.parametrize(
    ("cells", "problem"),
    [
        ({"Serial number": "51", "Parallel": "Gold Foil"}, "Only 50 of these were made, so the serial number can’t be 51."),
        ({"Serial number": "0"}, "Serial number: “0” isn’t a whole number."),
        ({"Grade": "11", "Grading company": "PSA"}, "There is no grade “11” from “PSA”."),
        ({"Grade": "10"}, "There is no grade “10” from “”."),
        ({"Grade": "10", "Grading company": "PSA", "Condition": "Mint"}, "A card is graded or raw, not both."),
        ({"Slab number": "123"}, "Only a graded card has a slab number."),
        ({"Slab number": "1.23E+11", "Grade": "10", "Grading company": "PSA"},
         "Slab number: A spreadsheet rounded this number to 1.23E+11. Type it again in a cell with the format Text."),
        ({"Condition": "Nice"},
         "Condition: “Nice” isn’t one of Mint, Near mint, Excellent, Very good, Good, Fair, Poor."),
        ({"Purchase total": "12,50"}, "Purchase total: “12,50” isn’t an amount like 12.50."),
        ({"Purchase total": "-1"}, "Purchase total: “-1” isn’t an amount like 12.50."),
        ({"Purchase total": "99999999999"}, "Purchase total: “99999999999” isn’t an amount like 12.50."),
        ({"Purchase total": "5", "Share of purchase": "6"}, "The shares of its purchase add up to more than the total."),
        ({"Bought on": "14/06/2026"}, "Bought on: “14/06/2026” isn’t a day like 2026-06-14."),
        ({"Sold on": "2026-06-14"}, "A sold card needs both the day and the price."),
        ({"Selling costs": "0"}, "A sold card needs both the day and the price."),
        ({"Card ID": "7"}, "Card ID: Only an exported file has these. Leave it empty for something new."),
        ({"SKU": "x" * 101}, "SKU: It has 101 characters, and 100 is the most."),
    ],
)  # fmt: skip
def test_what_cannot_be_right_is_left_out(send, cells, problem):
    answer = send(as_file({**ROW, **cells}))

    assert problems(answer) == [(2, problem)]
    assert not InventoryItem.objects.exists() and not Inventory.objects.exists()


def test_a_day_that_has_not_come_yet(send):
    day = str((timezone.now() + timedelta(days=3)).date())

    assert problems(send(as_file({**ROW, "Bought on": day}))) == [(2, "Bought on: That day hasn’t come yet.")]


@pytest.mark.parametrize("company", ["BGS", "bvg", "Beckett"])
def test_a_short_beckett_number_gets_a_warning(send, company):
    row = {**ROW, "Grading company": company, "Grade": "9.5"}

    answer = send(as_file({**row, "Slab number": "12345678"}, {**row, "Slab number": '="0012345678"'}))

    assert (answer["adds"], answer["warning_count"]) == (2, 1)
    (warning,) = answer["warnings"]
    assert warning["row"] == 2
    assert "have 10 digits, and 12345678 has 8. A spreadsheet may have removed the zeros in front." in warning["text"]
    assert list(InventoryItem.objects.order_by("pk").values_list("cert_number", flat=True)) == ["12345678", "0012345678"]


def test_no_warning_for_other_companies(send):
    row = {**ROW, "Grading company": "PSA", "Grade": "10", "Slab number": "1234567"}

    assert send(as_file(row))["warning_count"] == 0


def test_skus_and_card_ids_are_used_once(user, collection, export, send):
    rows = as_dicts(export())
    copied = {**rows[0], "SKU": "", "Card ID": rows[0]["Card ID"]}
    new = {**ROW, "SKU": "NEW"}

    answer = send(as_file({**ROW, "SKU": '="0012"'}, new, {**new, "Card number": "2"}))
    assert problems(answer) == [(2, "You already have a card with the SKU 0012."), (4, "Row 3 has the same SKU.")]

    start_over(user)
    answer = send(as_file(rows[0], copied))
    assert problems(answer) == [(3, "Row 2 has the same card ID. Empty it to add another copy.")]


def test_shares_that_were_changed_in_the_file_stay(user, collection, export, send):
    rows = as_dicts(export())[:4]  # the lot of four for $100
    start_over(user)
    rows[0]["Share of purchase"] = "40"

    send(as_file(*rows))

    shares = InventoryItem.objects.order_by("pk").values_list("purchase_price", "purchase_price_typed")
    assert list(shares) == [
        (Decimal("40.00"), True), (Decimal("33.33"), True), (Decimal("13.34"), False), (Decimal("13.33"), False)
    ]  # fmt: skip


def test_rows_of_one_purchase_must_agree(user, collection, export, send):
    rows = as_dicts(export())[:2]
    start_over(user)
    rows[1]["Purchase total"] = "90"

    assert problems(send(as_file(*rows))) == [
        (3, "Its purchase has the same ID as the one in row 2, but not the same day, seller and total.")
    ]


# --- whole files -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("file", "reason"),
    [
        ("", "it has no Inventory or Release or Set or Card number."),
        ("Name,Team\nAda,Owls", "it has no Inventory or Release or Set or Card number."),
        (as_file(ROW).replace("Inventory", "inventory,Inventory", 1), "two columns called Inventory."),
        (as_file(ROW).splitlines()[0], "This file has no cards."),
        ("é".encode("latin-1"), "This isn’t a CSV file in UTF-8."),
        (b"a," * 2_000_001, "This file is larger than 4 MB."),
        ('Inventory,"' + "x" * 200_000, "This isn’t a CSV file."),
    ],
)  # fmt: skip
def test_files_that_cannot_be_read(send, file, reason):
    assert reason in send(file, 409)["detail"]


def test_a_file_can_have_too_many_cards(monkeypatch):
    monkeypatch.setattr(csv_file, "MOST_ROWS", 1)

    with pytest.raises(Refused, match="This file has 2 cards. Split it into files of at most 1."):
        read_file(as_file(ROW, ROW).encode(), NOW)


def test_the_number_of_queries_does_not_grow(user, client, versions, export):
    client.force_login(user)

    def file(copies):
        titles = {"Grading company": "PSA", "Grade": "10", "Purchase total": "10", "Bought on": "2026-06-14"}
        return as_file(*({**ROW, **titles, "Inventory": f"Box {n % 9}", "SKU": f"{copies}-{n}"} for n in range(copies)))

    def queries(address, copies):
        body = SimpleUploadedFile("cards.csv", file(copies).encode())
        with CaptureQueriesContext(connection) as captured:
            assert client.post(f"/api/inventory/{address}", {"file": body}).status_code == 200
        return len(captured)

    assert queries("import/preview", 1) == queries("import/preview", 300) <= 14
    queries("import", 9)  # makes the inventories
    assert queries("import", 10) == queries("import", 300) <= 30

    with CaptureQueriesContext(connection) as captured:
        export()
    assert len(captured) <= 14
