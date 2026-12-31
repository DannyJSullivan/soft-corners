"""Every write to what people own. Each one looks only at the rows of the user it is given."""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import BinaryIO
from uuid import uuid4

from django.db import IntegrityError, transaction
from django.db.models import QuerySet, Sum
from django.utils import timezone

from accounts.models import User
from accounts.services import save_preference
from catalog.models import GraderGrade
from catalog.queries import get_versions
from inventory.models import Inventory, InventoryItem, InventoryValue, ItemPhoto, PhotoSide, Purchase
from inventory.ports import CardSale, photo_store
from inventory.queries import NO_ITEM, NO_PURCHASE, needed_store, values_now
from inventory.queries.csv_files import ImportPreview, read_cards
from inventory.rules import (
    FUTURE_DAY,
    GRADED_AND_RAW,
    NOT_GRADED,
    Screen,
    columns_preference,
    not_given,
    serial_too_high,
    settle_estimate,
    settle_grading,
    shares,
    sku_taken,
    split,
)
from inventory.rules.photos import (
    ALL_PHOTOS,
    DELETED,
    KEPT,
    LEFT_OVER,
    LONG_SIDE,
    MOST_PHOTOS,
    SMALL_SIDE,
    NotPlain,
    check_photo,
    file_names,
    folders_of,
    owner,
    upload_keys,
)
from shared.dates import is_future
from shared.errors import NotFound, Refused

NO_INVENTORY = "There is no such inventory."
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


def add_copies(user: User, inventory_id: int, version_id: int, shared: dict, copies: list[dict]) -> list[int]:
    """Adds one card for each of `copies`, which hold what differs: SKU, serial number and slab number. `shared`
    can name the purchase they join, or hold the details of a new one. Returns their IDs, in the same order."""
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
        items = InventoryItem.objects.bulk_create(
            InventoryItem(user=user, inventory_id=inventory_id, variant_id=version_id, purchase_id=purchase, **row)
            for row in rows
        )
        if purchase:
            _split_again(user, {purchase})
    return [item.pk for item in items]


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
        _drop_photos(ItemPhoto.objects.filter(item__in=items))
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
        raise Refused(GRADED_AND_RAW)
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
        raise Refused(serial_too_high(highest, print_run))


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
        raise Refused(sku_taken(taken.first() or skus[0])) from error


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


# --- a CSV file ------------------------------------------------------------------------


def import_cards(user: User, file: BinaryIO) -> ImportPreview:
    """Adds the cards of a file that aren't here yet, except those in rows with a problem. Returns what it did, which
    is what preview_import says before."""
    skus: list[str] = []
    with _saving_cards(user, skus):
        _one_at_a_time(user)
        new, done = read_cards(user, file)
        skus += [sku for card in new.cards if (sku := card.details["sku"])]
        Inventory.objects.bulk_create(
            [Inventory(user=user, name=name) for name in new.new_inventories], ignore_conflicts=True
        )
        inventories = dict(Inventory.objects.filter(user=user).values_list("name", "pk"))
        Purchase.objects.bulk_create(
            [Purchase(user=user, permanent_id=pk, **bought) for pk, bought in new.new_purchases.items()],
            batch_size=1000,
        )
        joined = {card.purchase for card in new.cards if card.purchase}
        purchases = Purchase.objects.filter(user=user, permanent_id__in=joined)
        purchases = dict(purchases.values_list("permanent_id", "pk")) if joined else {}
        InventoryItem.objects.bulk_create(
            [
                InventoryItem(
                    user=user,
                    inventory_id=inventories[card.inventory],
                    purchase_id=purchases.get(card.purchase),
                    **card.details,
                )
                for card in new.cards
            ],
            batch_size=1000,
        )
        _split_again(user, purchases.values())
    return done


# --- photos ----------------------------------------------------------------------------


@dataclass(frozen=True)
class PhotoUpload:
    """Two addresses that each take one JPEG of the size that was asked for, for a few minutes."""

    upload: str
    url: str
    small_url: str


def start_upload(user: User, item_id: int, size: int, small_size: int) -> PhotoUpload:
    """The browser sends the files straight to the photo store, and add_photo then checks and keeps them."""
    store = needed_store()
    _check_item(user, item_id)
    stored = ItemPhoto.objects.aggregate(size=Sum("size", default=0))["size"]
    if stored + size + small_size > ALL_PHOTOS:
        raise Refused("There is no room for more photos on this site.")
    upload = uuid4().hex
    large, small = file_names(upload_keys(user.pk, upload)[0])
    return PhotoUpload(upload, store.upload_link(large, size), store.upload_link(small, small_size))


def add_photo(user: User, item_id: int, upload: str, side: PhotoSide) -> None:
    """Keeps an upload, unless its files hold more than a picture. A new front or back replaces the old one."""
    store = needed_store()
    _check_item(user, item_id)
    waiting, kept = upload_keys(user.pk, upload)
    files = [store.read(name) for name in file_names(waiting)]
    if None in files:
        raise Refused("The photo didn’t arrive. Try again.")
    try:
        for file, longest in zip(files, (LONG_SIDE, SMALL_SIDE), strict=True):
            check_photo(file.body, longest)
    except NotPlain as error:
        store.delete(file_names(waiting))
        raise Refused(f"This photo can’t be kept. {error}") from error
    for file, name in zip(files, file_names(kept), strict=True):
        store.move(file, name)
    try:
        with transaction.atomic():
            _lock(user, [item_id])
            photos = ItemPhoto.objects.filter(item=item_id)
            if side != PhotoSide.OTHER:
                _drop_photos(photos.filter(side=side))
            if photos.count() >= MOST_PHOTOS:
                raise Refused(f"A card can have {MOST_PHOTOS} photos. Remove one first.")
            size = sum(len(file.body) for file in files)
            ItemPhoto.objects.create(item_id=item_id, side=side, storage_key=kept, size=size)
    except (NotFound, Refused):
        store.delete(file_names(kept))
        raise


def remove_photo(user: User, photo_id: int) -> int:
    """Returns the ID of the card it was of."""
    with transaction.atomic():
        photo = ItemPhoto.objects.filter(item__user=user, pk=photo_id).first()
        if photo is None:
            raise NotFound("There is no such photo.")
        _drop_photos(ItemPhoto.objects.filter(pk=photo.pk))
    return photo.item_id


def _check_item(user: User, item_id: int) -> None:
    if not InventoryItem.objects.filter(user=user, pk=item_id).exists():
        raise NotFound(NO_ITEM)


def _drop_photos(photos: QuerySet[ItemPhoto]) -> None:
    """Deletes these photos, and their files once that is certain. When the photo store doesn't answer then,
    tidy_photos deletes the files later."""
    names = [name for key in photos.values_list("storage_key", flat=True) for name in file_names(key)]
    photos.delete()
    store = photo_store()
    if names and store:
        transaction.on_commit(lambda: store.delete(names), robust=True)


def delete_files_of(user_id: int) -> None:
    """Every file of someone whose account is gone, also uploads that were never finished."""
    if store := photo_store():
        for folder in folders_of(user_id):
            store.delete(store.files(folder))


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


def tidy_photos(now: datetime) -> int:
    """Deletes files that no photo has, such as when the photo store didn't answer. Returns how many."""
    store = photo_store()
    if store is None:
        return 0
    # The files first, so that a photo added in between is among the rows.
    files = store.files(KEPT)
    keys = ItemPhoto.objects.values_list("storage_key", flat=True)
    known = {name for key in keys for name in file_names(key)}
    deleted = {owner(name) for name in store.files(DELETED)}
    # An old backup can bring an account back. Its files stay until delete_again deletes it.
    deleted -= set(User.objects.filter(pk__in=deleted).values_list("pk", flat=True))
    of_deleted = [name for name in files if owner(name) in deleted]
    store.delete(of_deleted)

    left = [
        name
        for name, saved_at in files.items()
        if name not in known and saved_at < now - LEFT_OVER and owner(name) not in deleted
    ]
    if left and not known:
        raise Refused(f"The database has no photos, and the photo store has {len(files)} files. Nothing was deleted.")
    store.delete(left)
    return len(of_deleted) + len(left)
