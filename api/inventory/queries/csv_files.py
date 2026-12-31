"""Everything someone owns as a CSV file, and what importing such a file would do."""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import BinaryIO
from uuid import UUID, uuid5

from django.db.models import Count, Q, Sum
from django.utils import timezone

from accounts.models import User
from catalog.models import CardVariant, GraderGrade
from catalog.queries import CardInfo, Version, VersionName, find_versions, get_versions
from inventory.models import Inventory, InventoryItem, InventoryValue, Purchase
from inventory.ports import CardFromFile, CardsFromFile
from inventory.rules import serial_too_high, settle_estimate, sku_taken
from inventory.rules.csv_file import (
    ADDED_COLUMNS,
    INVENTORY_COLUMNS,
    MOST_BYTES,
    PURCHASE,
    VALUE_COLUMNS,
    FileRow,
    read_file,
    slab_warning,
    write_file,
    write_files,
)

MOST_NOTES = 200  # rows with a problem that a preview lists, and as many with a warning

# The fields of InventoryItem that a file holds as they are.
_SAME = (
    "permanent_id", "serial_number", "sku", "condition", "cert_number", "grading_cost", "value_override",
    "value_override_on", "purchase_price", "purchase_price_typed", "sold_on", "sold_price", "selling_costs",
    "storage_location", "notes",
)  # fmt: skip


def export_cards(user: User) -> str:
    """Every card in every inventory, sold or not, in the order they were added."""
    return write_file(_all_cards(user))


def export_to_import(user: User) -> list[str]:
    """The same, in as many files as it takes to import each of them."""
    return write_files(_all_cards(user))


def export_inventories(user: User) -> str:
    """Every inventory, the empty ones too."""
    inventories = Inventory.objects.filter(user=user).annotate(cards=Count("inventoryitem")).order_by("pk")
    return write_file(inventories.values(*INVENTORY_COLUMNS), INVENTORY_COLUMNS)


def export_values(user: User) -> str:
    """What each inventory was worth, every night since its first card."""
    nights = InventoryValue.objects.filter(inventory__user=user).order_by("inventory", "as_of")
    return write_file(nights.values(*VALUE_COLUMNS), VALUE_COLUMNS)


def export_dates(user: User) -> str:
    """When each card and purchase was added. The file with the cards has their IDs, and the import has no use for
    the dates."""
    added = (
        {"what": what, "permanent_id": permanent_id, "created_at": created_at}
        for what, model in (("Card", InventoryItem), ("Purchase", Purchase))
        for permanent_id, created_at in model.objects.filter(user=user)
        .order_by("pk")
        .values_list("permanent_id", "created_at")
    )
    return write_file(added, ADDED_COLUMNS)


def names_of(variant: CardVariant, versions: Mapping[int, tuple[CardInfo, Version]]) -> dict[str, object]:
    """The words that the import finds a version by, and its players."""
    return {
        "release": variant.card.set.release.name,
        "set": variant.card.set.name,
        "number": variant.card.number,
        "variation": variant.card.variation_label,
        "parallel": variant.parallel.name,
        "player": versions[variant.pk][0].name,
    }


def _all_cards(user: User) -> list[dict[str, object]]:
    related = ("inventory", "purchase", "grade__grader", "variant__card__set__release", "variant__parallel")
    items = list(InventoryItem.objects.filter(user=user).select_related(*related).order_by("pk"))
    versions = get_versions({item.variant_id for item in items}) if items else {}
    return [
        {
            **{name: getattr(item, name) for name in _SAME},
            "inventory": item.inventory.name,
            **names_of(item.variant, versions),
            "grader": item.grade and item.grade.grader.code,
            "grade": item.grade and item.grade.label,
            "purchase_id": item.purchase and item.purchase.permanent_id,
            **{name: getattr(item.purchase, name, None) for name in PURCHASE},
        }
        for item in items
    ]


# --- importing -------------------------------------------------------------------------


@dataclass(frozen=True)
class RowNote:
    row: int  # as a spreadsheet counts them
    card: str
    text: str


@dataclass(frozen=True)
class FileInventory:
    name: str
    cards: int  # that the file adds
    is_new: bool


@dataclass(frozen=True)
class ImportPreview:
    adds: int
    already_here: int  # these stay as they are, whatever the file says
    inventories: list[FileInventory]  # that get cards
    problem_count: int  # rows that aren't imported
    problems: list[RowNote]  # the first MOST_NOTES of them
    warning_count: int  # rows that are imported, and worth a look
    warnings: list[RowNote]
    notes: list[str]  # about the whole file


def preview_import(user: User, file: BinaryIO) -> ImportPreview:
    return read_cards(user, file)[1]


def read_cards(user: User, file: BinaryIO) -> tuple[CardsFromFile, ImportPreview]:
    """The cards of a file that aren't here yet, and what to tell the user. The number of queries is the same
    however many cards there are."""
    now = timezone.now()
    read = read_file(file.read(MOST_BYTES + 1), now)
    items = InventoryItem.objects.filter(user=user)
    given = {row.card["permanent_id"] for row in read.rows}
    here = set(items.filter(permanent_id__in=given - {None}).values_list("permanent_id", flat=True))
    rows = [row for row in read.rows if row.card["permanent_id"] not in here]

    _find_repeats(rows, "permanent_id", "Row {} has the same card ID. Empty it to add another copy.")
    versions = _find_versions(rows)
    grades = _find_grades(rows)
    _check_skus(user, rows)
    purchases = _find_purchases(user, rows)

    good = [row for row in rows if not row.problems]
    names = set(Inventory.objects.filter(user=user).values_list("name", flat=True))
    counts = Counter(row.card["inventory"] for row in good)
    cards = [
        CardFromFile(
            inventory=row.card["inventory"],
            purchase=_purchase_id(row),
            details={
                **settle_estimate({name: row.card[name] for name in _SAME}, now.date()),
                "variant_id": versions[row.number],
                "grade_id": grades.get(row.number),
            },
        )
        for row in good
    ]
    wrong, odd = [row for row in rows if row.problems], [row for row in good if row.warnings]
    preview = ImportPreview(
        adds=len(good),
        already_here=len(read.rows) - len(rows),
        inventories=[FileInventory(name, cards, name not in names) for name, cards in counts.items()],
        problem_count=len(wrong),
        problems=[RowNote(row.number, row.name, " ".join(row.problems)) for row in wrong[:MOST_NOTES]],
        warning_count=len(odd),
        warnings=[RowNote(row.number, row.name, " ".join(row.warnings)) for row in odd[:MOST_NOTES]],
        notes=read.notes,
    )
    used = {card.purchase for card in cards}
    new_purchases = {pk: bought for pk, bought in purchases.items() if pk in used}
    return CardsFromFile(cards, [name for name in counts if name not in names], new_purchases), preview


def _find_repeats(rows: Collection[FileRow], key: str, problem: str) -> None:
    first: dict[object, int] = {}
    for row in rows:
        if (value := row.card[key]) is not None and first.setdefault(value, row.number) != row.number:
            row.problems.append(problem.format(first[value]))


def _find_versions(rows: Collection[FileRow]) -> dict[int, int]:
    """The version that each row is a copy of, by the row's number."""
    parts = ("release", "set", "number")
    names = {
        row.number: VersionName(*(row.card[part] for part in parts), row.card["variation"] or "", row.card["parallel"])
        for row in rows
        if all(row.card[part] for part in parts)
    }
    found = find_versions(set(names.values()))
    versions = {}
    for row in rows:
        version = found.get(names.get(row.number))
        if isinstance(version, str):
            row.problems.append(version)
        elif version:
            versions[row.number] = version.id
            serial = row.card["serial_number"]
            if serial and version.print_run and serial > version.print_run:
                row.problems.append(serial_too_high(serial, version.print_run))
    return versions


def _find_grades(rows: Collection[FileRow]) -> dict[int, int]:
    """The grade of each row that has one, by the row's number. A company goes by its code or its name."""
    codes, grades = {}, {}
    for pk, code, name, label in GraderGrade.objects.values_list("pk", "grader__code", "grader__name", "label"):
        codes |= {code.lower(): code, name.lower(): code}
        grades[code, label.lower()] = pk
    found = {}
    for row in rows:
        grader, label, cert = (row.card[key] for key in ("grader", "grade", "cert_number"))
        if not grader and not label:
            continue
        code = codes.get((grader or "").lower())
        if grade := grades.get((code, (label or "").lower())):
            found[row.number] = grade
        else:
            row.problems.append(f"There is no grade “{label or ''}” from “{grader or ''}”.")
        if code and cert and (warning := slab_warning(code, cert)):
            row.warnings.append(warning)
    return found


def _check_skus(user: User, rows: Collection[FileRow]) -> None:
    skus = {row.card["sku"] for row in rows} - {None}
    taken = set(InventoryItem.objects.filter(user=user, sku__in=skus).values_list("sku", flat=True))
    for row in rows:
        if row.card["sku"] in taken:
            row.problems.append(sku_taken(row.card["sku"]))
    _find_repeats(rows, "sku", "Row {} has the same SKU.")


def _purchase_id(row: FileRow) -> UUID | None:
    """Null = the row says nothing about a purchase. One without an ID is for that card alone."""
    if row.card["purchase_id"] or all(row.card[key] is None for key in PURCHASE):
        return row.card["purchase_id"]
    return uuid5(row.card["permanent_id"], "purchase")


def _find_purchases(user: User, rows: Collection[FileRow]) -> dict[UUID, dict]:
    """The purchases that aren't here yet, by permanent ID. One that is here keeps its own details."""
    together = defaultdict(list)
    for row in rows:
        if not row.problems and (purchase := _purchase_id(row)):
            together[purchase].append(row)
    typed = Sum("inventoryitem__purchase_price", filter=Q(inventoryitem__purchase_price_typed=True), default=Decimal(0))
    here = Purchase.objects.filter(user=user, permanent_id__in=together).annotate(typed=typed)
    here = {pk: (total, typed) for pk, total, typed in here.values_list("permanent_id", "total_cost", "typed")}
    new = {}
    for purchase, its_rows in together.items():
        bought = {key: its_rows[0].card[key] for key in PURCHASE}
        total, given = here.get(purchase, (bought["total_cost"], Decimal(0)))
        given += sum(row.card["purchase_price"] for row in its_rows if row.card["purchase_price_typed"])
        if total is not None and given > total:
            for row in its_rows:
                row.problems.append("The shares of its purchase add up to more than the total.")
        if purchase not in here:
            new[purchase] = bought
    return new
