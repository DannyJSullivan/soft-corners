"""Every write to what people own. Each one looks only at the rows of the user it is given."""

from collections import Counter
from collections.abc import Collection
from contextlib import contextmanager
from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from accounts.services import save_preference
from catalog.models import GraderGrade
from catalog.queries import get_versions
from inventory.models import Inventory, InventoryItem, InventoryValue
from inventory.queries import values_now
from inventory.rules import Screen, columns_preference, settle_estimate, settle_grading
from shared.dates import is_future
from shared.errors import NotFound, Refused

NO_INVENTORY = "There is no such inventory."
NO_ITEM = "One of these cards is not in your inventories."
NOT_GRADED = "Only a graded card has a slab number."
OF_ONE_COPY = ("sku", "serial_number", "cert_number")


def save_columns(user: User, screen: Screen, chosen: list[str]) -> None:
    save_preference(user, columns_preference(screen), chosen)


# --- inventories -----------------------------------------------------------------------


def create_inventory(user: User, name: str) -> Inventory:
    with _name_is_free(name):
        return Inventory.objects.create(user=user, name=name)


def rename_inventory(user: User, inventory_id: int, name: str) -> None:
    with _name_is_free(name):
        if not Inventory.objects.filter(user=user, pk=inventory_id).update(name=name):
            raise NotFound(NO_INVENTORY)


def delete_inventory(user: User, inventory_id: int) -> None:
    """Only an empty one, because the database would delete its cards too."""
    with transaction.atomic():
        # The lock makes a card that is being added right now wait, and then fail.
        inventory = Inventory.objects.select_for_update().filter(user=user, pk=inventory_id).first()
        if inventory is None:
            raise NotFound(NO_INVENTORY)
        if InventoryItem.objects.filter(inventory=inventory).exists():
            raise Refused("This inventory still has cards. Move or remove them first.")
        inventory.delete()


@contextmanager
def _name_is_free(name: str):
    try:
        with transaction.atomic():
            yield
    except IntegrityError as error:
        if "inventory_name_key" not in str(error):
            raise
        raise Refused(f"You already have an inventory called {name}.") from error


# --- cards -----------------------------------------------------------------------------


def add_copies(user: User, inventory_id: int, version_id: int, shared: dict, copies: list[dict]) -> None:
    """Adds one card for each of `copies`, which hold what differs: SKU, serial number and slab number."""
    version = get_versions([version_id]).get(version_id)
    if version is None:
        raise NotFound("There is no such version of a card.")
    _check_serials([copy.get("serial_number") for copy in copies], version[1].print_run)
    _check_grade(shared)
    shared = _dated(shared)
    if not shared.get("grade_id") and any(copy.get("cert_number") for copy in copies):
        raise Refused(NOT_GRADED)
    rows = [{**shared, **copy} for copy in copies]
    skus = [row["sku"] for row in rows if row.get("sku")]
    if twice := [sku for sku, times in Counter(skus).items() if times > 1]:
        raise Refused(f"Two of these copies have the SKU {twice[0]}.")
    with _saving_cards(user, skus):
        _check_inventory(user, inventory_id)
        InventoryItem.objects.bulk_create(
            InventoryItem(user=user, inventory_id=inventory_id, variant_id=version_id, **row) for row in rows
        )


def edit_items(user: User, item_ids: Collection[int], changes: dict) -> None:
    """Changes or moves all of these cards, or none of them. `changes` holds only what was sent."""
    several = len(set(item_ids)) > 1
    if several and any(changes.get(name) is not None for name in OF_ONE_COPY):
        raise Refused("A SKU, serial number or slab number belongs to one card. Change those one card at a time.")
    _check_grade(changes)
    changes = _dated(settle_grading(changes))
    with _saving_cards(user, [changes["sku"]] if changes.get("sku") else []):
        items = _lock(user, item_ids)
        if "inventory_id" in changes:
            _check_inventory(user, changes["inventory_id"])
        if changes.get("cert_number") and not changes.get("grade_id", items[0].grade_id):
            raise Refused(NOT_GRADED)
        if changes.get("serial_number"):
            version = get_versions([items[0].variant_id]).get(items[0].variant_id)
            _check_serials([changes["serial_number"]], version[1].print_run if version else None)
        if changes:
            InventoryItem.objects.filter(user=user, pk__in=item_ids).update(**changes)


def remove_items(user: User, item_ids: Collection[int]) -> None:
    """Removes all of these cards, or none of them."""
    with transaction.atomic():
        _lock(user, item_ids)
        InventoryItem.objects.filter(user=user, pk__in=item_ids).delete()


def _lock(user: User, item_ids: Collection[int]) -> list[InventoryItem]:
    items = list(InventoryItem.objects.select_for_update().filter(user=user, pk__in=item_ids).order_by("pk"))
    if len(items) != len(set(item_ids)):
        raise NotFound(NO_ITEM)
    return items


def _check_inventory(user: User, inventory_id: int) -> None:
    if not Inventory.objects.filter(user=user, pk=inventory_id).exists():
        raise NotFound(NO_INVENTORY)


def _check_grade(details: dict) -> None:
    grade = details.get("grade_id")
    if details.get("condition") and (grade or details.get("cert_number")):
        raise Refused("A card is graded or raw, not both.")
    if grade and not GraderGrade.objects.filter(pk=grade).exists():
        raise Refused("There is no such grade.")


def _dated(details: dict) -> dict:
    """The day comes from the user's own computer or phone, because only that knows their time zone."""
    now = timezone.now()
    if details.get("value_override_on") and is_future(details["value_override_on"], now):
        raise Refused("That day hasn’t come yet.")
    return settle_estimate(details, now.date())


def _check_serials(serials: list[int | None], print_run: int | None) -> None:
    highest = max(filter(None, serials), default=0)
    if print_run and highest > print_run:
        raise Refused(f"Only {print_run} of these were made, so the serial number can’t be {highest}.")


@contextmanager
def _saving_cards(user: User, skus: list[str]):
    """All in one transaction, with a reason when the database refuses it."""
    try:
        with transaction.atomic():
            yield
    except IntegrityError as error:
        if "inventory_item_inventory_of_user" in str(error):  # deleted a moment ago, in another window
            raise NotFound(NO_INVENTORY) from error
        if "one_sku_per_user" not in str(error):
            raise
        taken = InventoryItem.objects.filter(user=user, sku__in=skus).order_by("pk").values_list("sku", flat=True)
        raise Refused(f"You already have a card with the SKU {taken.first() or skus[0]}.") from error


# --- every night -----------------------------------------------------------------------


def save_daily_values(day: date) -> int:
    """Saves what every inventory with cards is worth, for the chart. Running it again replaces that day's rows."""
    rows = [InventoryValue(as_of=day, **row) for row in values_now()]
    InventoryValue.objects.bulk_create(
        rows,
        batch_size=1000,
        update_conflicts=True,
        unique_fields=["inventory", "as_of"],
        update_fields=["market_value", "cost_basis", "priced_items", "unpriced_items"],
    )
    return len(rows)
