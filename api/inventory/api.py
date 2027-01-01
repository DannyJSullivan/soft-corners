"""What people own. Every call needs a signed-in user, and answers only about that user's rows.

Someone else's inventory or card gets the same 404 as one that doesn't exist. config/tests/test_private.py
tries every call here as a stranger, and fails when a new one isn't on its list.
"""

from datetime import date
from typing import Annotated, Literal

from allauth.core.ratelimit import consume
from django.http import HttpResponse
from ninja import File, Query, Router, Schema, Status, UploadedFile
from ninja.security import django_auth
from pydantic import AfterValidator, Field

from accounts.services import EVERYONE
from inventory import queries, services
from inventory.models import Condition, PhotoSide
from inventory.ports import CardSale
from inventory.queries import csv_files
from inventory.rules import (
    CARD,
    COLUMNS,
    MOST_COPIES,
    NAME_LENGTH,
    NOTES_LENGTH,
    TEXT_LENGTH,
    Screen,
    many_lines,
    one_line,
)
from inventory.rules.photos import MOST_BYTES
from shared.errors import Refused
from shared.numbers import MAX_ID, MAX_INTEGER, Money

router = Router(auth=django_auth)

Id = Annotated[int, Field(ge=1, le=MAX_ID)]
MOST_ITEMS = 5000
Items = Annotated[list[Id], Field(min_length=1, max_length=MOST_ITEMS)]
# An empty box means there is nothing to save.
Text = Annotated[str, Field(max_length=TEXT_LENGTH), AfterValidator(lambda text: one_line(text) or None)]
Notes = Annotated[str, Field(max_length=NOTES_LENGTH), AfterValidator(lambda text: many_lines(text) or None)]
Name = Annotated[str, AfterValidator(one_line), Field(min_length=1, max_length=NAME_LENGTH)]


class InventoryName(Schema):
    name: Name


class ItemParams(Schema):
    find: Annotated[str, Field(max_length=100), AfterValidator(one_line)] = ""
    team: Id | None = None
    set: Id | None = None
    parallel: Text | None = None
    grade: Literal[queries.GRADED, queries.RAW] | Id | None = None
    show: Literal[*queries.SHOWS] = "owned"
    sort: Literal[*queries.SORTS, *(f"-{key}" for key in queries.SORTS)] = CARD
    view: Literal[*queries.PAGE_SIZES] = "table"
    page: int = Field(1, ge=1, le=100_000)


class Copy(Schema):
    """What differs from one copy to the next."""

    sku: Text | None = None
    serial_number: int | None = Field(None, ge=1, le=MAX_INTEGER)
    cert_number: Text | None = None


class PurchaseDetails(Schema):
    purchased_on: date | None = None
    source: Text | None = None
    total_cost: Money | None = None  # everything paid, for all of its cards


class Details(Schema):
    """What several copies can share."""

    condition: Condition | None = None
    grade_id: Id | None = None
    value_override: Money | None = None  # for each copy
    value_override_on: date | None = None  # today, where the user is
    grading_cost: Money | None = None  # for each copy
    purchase: Id | PurchaseDetails | None = None  # one to join, or a new one
    storage_location: Text | None = None
    notes: Notes | None = None


class NewCopies(Details):
    version_id: Id
    copies: list[Copy] = Field(min_length=1, max_length=MOST_COPIES)


class Changes(Copy, Details):
    """Only what is sent is changed. Null empties it."""

    inventory_id: Id = None  # moves the cards


class ItemChanges(Schema):
    items: Items
    changes: Changes


class ItemList(Schema):
    items: Items


class Share(Schema):
    item_id: Id
    share: Money | None  # null = an even split of what the other shares leave


class PurchaseChanges(PurchaseDetails):
    """Only what is sent is changed. Null empties it."""

    shares: list[Share] = Field([], max_length=MOST_ITEMS)


class SaleOfItems(Schema):
    """One price for one card, or for several that were sold together and split it."""

    items: Items
    price: Money
    costs: Money | None = None  # fees and shipping


class SoldItems(Schema):
    sold_on: date
    sales: list[SaleOfItems] = Field(min_length=1, max_length=MOST_COPIES)


class PhotoSizes(Schema):
    """In bytes. The links then take files of exactly these sizes."""

    size: int = Field(ge=1, le=MOST_BYTES)
    small_size: int = Field(ge=1, le=MOST_BYTES)


class NewPhoto(Schema):
    upload: str = Field(pattern="^[0-9a-f]{32}$")
    side: PhotoSide


class ChosenColumns(Schema):
    screen: Screen = Screen.DESKTOP
    columns: list[Literal[*COLUMNS]] = Field(max_length=len(COLUMNS))


@router.get("", response=queries.Overview, operation_id="get_overview")
def get_overview(request):
    return queries.get_overview(request.user)


@router.post("", response={201: queries.InventorySummary}, operation_id="create_inventory")
def create_inventory(request, body: InventoryName):
    inventory = services.create_inventory(request.user, body.name)
    return Status(201, queries.InventorySummary(inventory.pk, inventory.name, 0))


@router.put("/columns", response={204: None}, operation_id="save_columns")
def save_columns(request, body: ChosenColumns):
    services.save_columns(request.user, body.screen, body.columns)
    return Status(204, None)


@router.get("/export", operation_id="export_cards")
def export_cards(request):
    """A CSV file. The web app's link gives it its name, with the day where the user is."""
    headers = {"Content-Disposition": "attachment"}
    return HttpResponse(csv_files.export_cards(request.user), content_type="text/csv; charset=utf-8", headers=headers)


@router.post("/import/preview", response=csv_files.ImportPreview, operation_id="preview_import")
def preview_import(request, file: File[UploadedFile]):
    return csv_files.preview_import(request.user, file)


@router.post("/import", response=csv_files.ImportPreview, operation_id="import_cards")
def import_cards(request, file: File[UploadedFile]):
    return services.import_cards(request.user, file)


@router.get("/owned", response=list[queries.OwnedVersion], operation_id="owned_versions")
def owned_versions(request, card: Annotated[list[Id], Query(min_length=1, max_length=100)]):
    return queries.owned_versions(request.user, card)


@router.get("/players/{int:person_id}", response=list[queries.OwnedCard], operation_id="player_cards")
def player_cards(request, person_id: int):
    return queries.player_cards(request.user, person_id)


@router.get("/lines", response=list[queries.Line], operation_id="owned_lines")
def owned_lines(request, card: Annotated[Id, Query()]):
    return queries.owned_lines(request.user, card)


@router.patch("/items", response={204: None}, operation_id="edit_items")
def edit_items(request, body: ItemChanges):
    services.edit_items(request.user, body.items, body.changes.dict(exclude_unset=True))
    return Status(204, None)


@router.post("/items/remove", response={204: None}, operation_id="remove_items")
def remove_items(request, body: ItemList):
    services.remove_items(request.user, body.items)
    return Status(204, None)


@router.post("/items/sell", response={204: None}, operation_id="sell_items")
def sell_items(request, body: SoldItems):
    services.sell_items(request.user, body.sold_on, [CardSale(**sale.dict()) for sale in body.sales])
    return Status(204, None)


@router.post("/items/undo-sale", response={204: None}, operation_id="undo_sale")
def undo_sale(request, body: ItemList):
    services.undo_sale(request.user, body.items)
    return Status(204, None)


@router.get("/items/{int:item_id}/photos", response=queries.CardPhotos, operation_id="get_photos")
def get_photos(request, item_id: int):
    return queries.get_photos(request.user, item_id)


@router.post("/items/{int:item_id}/photos/upload", response={201: services.PhotoUpload}, operation_id="start_upload")
def start_upload(request, item_id: int, body: PhotoSizes):
    if not consume(request, action="photo", user=request.user):
        raise Refused("That’s a lot of photos at once. Wait a minute.")
    if not consume(request, action="photos_a_day", user=request.user, key=EVERYONE):
        raise Refused("Today’s limit for photos is reached. Go on tomorrow.")
    return Status(201, services.start_upload(request.user, item_id, body.size, body.small_size))


@router.post("/items/{int:item_id}/photos", response={201: queries.CardPhotos}, operation_id="add_photo")
def add_photo(request, item_id: int, body: NewPhoto):
    services.add_photo(request.user, item_id, body.upload, body.side)
    return Status(201, queries.get_photos(request.user, item_id))


@router.delete("/photos/{int:photo_id}", response=queries.CardPhotos, operation_id="remove_photo")
def remove_photo(request, photo_id: int):
    """Answers with the photos that the card still has."""
    return queries.get_photos(request.user, services.remove_photo(request.user, photo_id))


@router.get("/purchases", response=list[queries.PurchaseSummary], operation_id="get_purchases")
def get_purchases(request):
    return queries.get_purchases(request.user)


@router.get("/purchases/{int:purchase_id}", response=queries.PurchasePage, operation_id="get_purchase")
def get_purchase(request, purchase_id: int):
    return queries.get_purchase(request.user, purchase_id)


@router.patch("/purchases/{int:purchase_id}", response={204: None}, operation_id="update_purchase")
def update_purchase(request, purchase_id: int, body: PurchaseChanges):
    typed = {card.item_id: card.share for card in body.shares}
    services.update_purchase(request.user, purchase_id, body.dict(exclude_unset=True, exclude={"shares"}), typed)
    return Status(204, None)


@router.patch("/{int:inventory_id}", response={204: None}, operation_id="rename_inventory")
def rename_inventory(request, inventory_id: int, body: InventoryName):
    services.rename_inventory(request.user, inventory_id, body.name)
    return Status(204, None)


@router.delete("/{int:inventory_id}", response={204: None}, operation_id="delete_inventory")
def delete_inventory(request, inventory_id: int):
    services.delete_inventory(request.user, inventory_id)
    return Status(204, None)


@router.get("/{int:inventory_id}/values", response=list[queries.DailyValue], operation_id="daily_values")
def daily_values(request, inventory_id: int):
    return queries.daily_values(request.user, inventory_id)


@router.get("/{int:inventory_id}/items", response=queries.InventoryPage, operation_id="get_inventory")
def get_inventory(request, inventory_id: int, params: Query[ItemParams]):
    return queries.get_inventory(request.user, inventory_id, queries.ItemFilters(**params.dict()))


@router.post("/{int:inventory_id}/items", response={201: ItemList}, operation_id="add_copies")
def add_copies(request, inventory_id: int, body: NewCopies):
    shared = body.dict(exclude={"version_id", "copies"})
    copies = [copy.dict() for copy in body.copies]
    items = services.add_copies(request.user, inventory_id, body.version_id, shared, copies)
    return Status(201, {"items": items})
