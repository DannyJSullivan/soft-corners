"""The shape of data that the inventory accepts, and what it needs from the place that keeps photos."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from django.conf import settings
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class CardSale:
    """One price for one card, or for several that were sold together."""

    items: Sequence[int]
    price: Decimal
    costs: Decimal | None  # fees and shipping


@dataclass(frozen=True)
class CardFromFile:
    """One row of an imported file, after every check."""

    inventory: str
    purchase: UUID | None
    details: Mapping[str, object]  # the other fields of InventoryItem


@dataclass(frozen=True)
class CardsFromFile:
    cards: Sequence[CardFromFile]
    new_inventories: Collection[str]
    new_purchases: Mapping[UUID, Mapping[str, object]]  # the fields of each, by its permanent ID


@dataclass(frozen=True)
class StoredFile:
    name: str
    tag: str  # changes when the file does
    body: bytes


class PhotoStore(Protocol):
    """Each call raises shared.errors.Unavailable when the store doesn't answer."""

    def upload_link(self, name: str, size: int) -> str:
        """Lets a browser save one JPEG of exactly this many bytes, for a few minutes."""

    def link(self, name: str) -> str:
        """Lets a browser see a file for a short time."""

    def read(self, name: str) -> StoredFile | None: ...

    def save_photo(self, name: str, body: bytes) -> None: ...

    def save_file(self, name: str, body: bytes) -> None: ...

    def move(self, file: StoredFile, name: str) -> None:
        """Fails when the file is no longer the one that was read."""

    def delete(self, names: Collection[str]) -> None: ...

    def files(self, folder: str) -> dict[str, datetime]:
        """The name of every file in a folder, and when it was saved."""


def photo_store() -> PhotoStore | None:
    """The one that config/ connects. None = this site takes no photos."""
    return import_string(settings.PHOTO_STORE)()
