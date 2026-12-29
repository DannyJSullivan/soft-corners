"""Every write to what people own. Each one looks only at the rows of the user it is given."""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from accounts.services import save_preference
from catalog.models import GraderGrade
from catalog.queries import get_versions
from inventory.models import Inventory, InventoryItem, InventoryValue, Purchase
from inventory.ports import CardSale
from inventory.queries import NO_PURCHASE, values_now
from inventory.rules import Screen, columns_preference, not_given, settle_estimate, settle_grading, shares, split
from shared.dates import is_future
from shared.errors import NotFound, Refused

NO_INVENTORY = "There is no such inventory."
NO_ITEM = "One of these cards is not in your inventories."
FUTURE_DAY = "That day hasn’t come yet."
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
            raise Refused("This inventory still has cards, and sold ones count too. Move or remove them first.")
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
    """Adds one card for each of `copies`, which hold what differs: SKU, serial number and slab number. `shared`
    can name the purchase they join, or hold the details of a new one."""
    version = get_versions([version_id]).get(version_id)
    if version is None:
        raise NotFound("There is no such version of a card.")
    _check_serials([copy.get("serial_number") for copy in copies], version[1].print_run)
    _check_grade(shared)
    shared = _dated(shared)
    bought = shared.pop("purchase", None)
    if not shared.get("grade_id") and any(copy.get("cert_number") for copy in copies):
        raise Refused(NOT_GRADED)
    rows = [{**shared, **copy} for copy in copies]
    skus = [row["sku"] for row in rows if row.get("sku")]
    if twice := [sku for sku, times in Counter(skus).items() if times > 1]:
        raise Refused(f"Two of these copies have the SKU {twice[0]}.")
    with _saving_cards(user, skus):
        _check_inventory(user, inventory_id)
        if bought:
            _one_at_a_time(user)
        purchase = _purchase(user, bought)
        InventoryItem.objects.bulk_create(
            InventoryItem(user=user, inventory_id=inventory_id, variant_id=version_id, purchase_id=purchase, **row)
            for row in rows
        )
        if purchase:
            _split_again(user, {purchase})


def edit_items(user: User, item_ids: Collection[int], changes: dict) -> None:
    """Changes or moves all of these cards, or none of them. `changes` holds only what was sent. Its purchase is
    one they join, the details of a new one, or None to take them out of theirs."""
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
        if "purchase" in changes:
            _join(user, items, _purchase(user, changes.pop("purchase")))
        if changes:
            InventoryItem.objects.filter(user=user, pk__in=item_ids).update(**changes)


def remove_items(user: User, item_ids: Collection[int]) -> None:
    """Removes all of these cards, or none of them. The other cards of a purchase then split its total."""
    with transaction.atomic():
        items = _lock(user, item_ids)
        InventoryItem.objects.filter(user=user, pk__in=item_ids).delete()
        _split_again(user, _purchases_of(items))


def _one_at_a_time(user: User) -> None:
    """Until this transaction ends, another change to the same user's cards waits. A purchase's shares depend on
    all of its cards, so two changes at once could each split it without seeing the other."""
    list(User.objects.select_for_update(no_key=True).filter(pk=user.pk).values_list("pk"))


def _lock(user: User, item_ids: Collection[int]) -> list[InventoryItem]:
    _one_at_a_time(user)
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
        raise Refused(FUTURE_DAY)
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


# --- purchases -------------------------------------------------------------------------


def update_purchase(user: User, purchase_id: int, changes: dict, typed: Mapping[int, Decimal | None]) -> None:
    """Changes what was paid, and the shares of the cards in `typed`. None = that card gets an even split again."""
    _check_purchased_on(changes)
    with transaction.atomic():
        _one_at_a_time(user)
        purchases = Purchase.objects.filter(user=user, pk=purchase_id)
        if not purchases.exists():
            raise NotFound(NO_PURCHASE)
        if changes:
            purchases.update(**changes)
        items = list(InventoryItem.objects.filter(user=user, purchase=purchase_id, pk__in=typed))
        if len(items) != len(typed):
            raise NotFound("One of these cards is no longer in this purchase.")
        for item in items:
            item.purchase_price = typed[item.pk]
            item.purchase_price_typed = typed[item.pk] is not None
        InventoryItem.objects.bulk_update(items, ["purchase_price", "purchase_price_typed"], batch_size=1000)
        _split_again(user, {purchase_id})


def _purchase(user: User, bought: int | dict | None) -> int | None:
    """The ID of the purchase that was picked, or of a new one with these details. Nothing filled in = none."""
    if isinstance(bought, int):
        if not Purchase.objects.filter(user=user, pk=bought).exists():
            raise NotFound(NO_PURCHASE)
        return bought
    if not bought or all(detail is None for detail in bought.values()):
        return None
    _check_purchased_on(bought)
    return Purchase.objects.create(user=user, **bought).pk


def _check_purchased_on(details: dict) -> None:
    if details.get("purchased_on") and is_future(details["purchased_on"], timezone.now()):
        raise Refused(FUTURE_DAY)


def _purchases_of(items: Collection[InventoryItem]) -> set[int]:
    return {item.purchase_id for item in items if item.purchase_id}


def _join(user: User, items: Collection[InventoryItem], purchase: int | None) -> None:
    """A card that is already in that purchase keeps the share its owner typed."""
    moved = [item for item in items if item.purchase_id != purchase]
    InventoryItem.objects.filter(user=user, pk__in=[item.pk for item in moved]).update(
        purchase=purchase, purchase_price=None, purchase_price_typed=False
    )
    changed = _purchases_of(moved)
    _split_again(user, changed | {purchase} if purchase else changed)


def _split_again(user: User, purchase_ids: Collection[int]) -> None:
    """Gives every card its share of these purchases. A purchase without cards is deleted."""
    if not purchase_ids:
        return
    cards = defaultdict(list)
    for item in InventoryItem.objects.filter(user=user, purchase__in=purchase_ids).order_by("pk"):
        cards[item.purchase_id].append(item)
    changed, empty = [], []
    for purchase in Purchase.objects.filter(user=user, pk__in=purchase_ids):
        items = cards[purchase.pk]
        if not items:
            empty.append(purchase.pk)
            continue
        typed = [item.purchase_price if item.purchase_price_typed else None for item in items]
        if purchase.total_cost is not None and not_given(purchase.total_cost, typed) < 0:
            raise Refused("The shares you typed add up to more than you paid.")
        for item, share in zip(items, shares(purchase.total_cost, typed), strict=True):
            if item.purchase_price != share:
                item.purchase_price = share
                changed.append(item)
    InventoryItem.objects.bulk_update(changed, ["purchase_price"], batch_size=1000)
    if empty:
        Purchase.objects.filter(user=user, pk__in=empty).delete()


# --- sold cards ------------------------------------------------------------------------


def sell_items(user: User, sold_on: date, sales: Sequence[CardSale]) -> None:
    """Marks cards as sold, or corrects a sale. The cards of one sale split its price and its fees."""
    if is_future(sold_on, timezone.now()):
        raise Refused(FUTURE_DAY)
    item_ids = [item_id for sale in sales for item_id in sale.items]
    if len(set(item_ids)) < len(item_ids):
        raise Refused("A card can only be sold once.")
    with transaction.atomic():
        items = {item.pk: item for item in _lock(user, item_ids)}
        for sale in sales:
            ways = len(sale.items)
            costs = [None] * ways if sale.costs is None else split(sale.costs, ways)
            for item_id, price, cost in zip(sale.items, split(sale.price, ways), costs, strict=True):
                item = items[item_id]
                item.sold_on, item.sold_price, item.selling_costs = sold_on, price, cost
        InventoryItem.objects.bulk_update(items.values(), ["sold_on", "sold_price", "selling_costs"], batch_size=1000)


def undo_sale(user: User, item_ids: Collection[int]) -> None:
    """Puts sold cards back among the ones the user has."""
    with transaction.atomic():
        _lock(user, item_ids)
        InventoryItem.objects.filter(user=user, pk__in=item_ids).update(
            sold_on=None, sold_price=None, selling_costs=None
        )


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
