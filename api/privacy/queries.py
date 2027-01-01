"""Everything that is kept about a user, for the user."""

import json
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

from allauth.account.models import EmailAddress
from django.db.models import Exists, OuterRef, QuerySet

from accounts.models import Role, User
from catalog.queries import get_versions
from inventory.models import ItemPhoto, PhotoSide
from inventory.ports import photo_store
from inventory.queries import csv_files, needed_store
from inventory.rules.csv_file import SALE_COLUMNS, write_file
from inventory.rules.photos import DELETED, deleted_name, file_names, owner
from pricing.models import PricePoint
from privacy import rules


@dataclass(frozen=True)
class DataFile:
    name: str
    text: str


@dataclass(frozen=True)
class PhotoFile:
    id: int
    name: str
    added: datetime


@dataclass(frozen=True)
class DownloadPart:
    """The photos of one ZIP."""

    photos: list[PhotoFile]
    bytes: int  # a little more than they really have


@dataclass(frozen=True)
class Download:
    files: list[DataFile]  # for the first part
    parts: list[DownloadPart]
    links_at_once: int  # the most photos that one call gives links for


@dataclass(frozen=True)
class PhotoLink:
    id: int
    url: str  # stops working after a while


def get_download(user: User) -> Download:
    """Everything but the photos themselves, which the browser gets straight from the photo store. A test in
    privacy/tests fails when a column with something of a user is missing here."""
    cards = csv_files.export_to_import(user)
    names = rules.cards_names(len(cards))
    files = {
        rules.READ_ME: rules.read_me(names),
        **dict(zip(names, cards, strict=True)),
        rules.SALES: _saved_sales(user),
        rules.VALUES: csv_files.export_values(user),
        rules.INVENTORIES: csv_files.export_inventories(user),
        rules.DATES: csv_files.export_dates(user),
        rules.ACCOUNT: _account(user),
    }
    return Download([DataFile(*file) for file in files.items()], _parts(user), rules.MOST_LINKS)


def photo_links(user: User, photo_ids: Collection[int]) -> list[PhotoLink]:
    """The large file of each of these photos. One that isn't the user's, or not any more, is left out."""
    store = needed_store()
    photos = ItemPhoto.objects.filter(item__user=user, pk__in=photo_ids).order_by("pk")
    return [PhotoLink(pk, store.link(file_names(key)[0])) for pk, key in photos.values_list("pk", "storage_key")]


def _saved_sales(user: User) -> str:
    related = ("grade__grader", "variant__card__set__release", "variant__parallel")
    sales = list(PricePoint.objects.filter(owner=user).select_related(*related).order_by("as_of", "pk"))
    versions = get_versions({sale.variant_id for sale in sales}) if sales else {}
    return write_file(
        (
            {
                **csv_files.names_of(sale.variant, versions),
                "grader": sale.grade and sale.grade.grader.code,
                "grade": sale.grade and sale.grade.label,
                **{key: getattr(sale, key) for key in ("price", "currency", "as_of", "source_url")},
            }
            for sale in sales
        ),
        SALE_COLUMNS,
    )


def _account(user: User) -> str:
    emails = user.emailaddress_set.order_by("pk").values("email", "verified", "primary")
    account = {
        "username": user.username,
        "email": user.email,
        "email_addresses": list(emails),
        "role": user.role,
        "currency": user.currency,
        "preferences": user.preferences,
        "joined": user.created_at.isoformat(),
        "last_signed_in": user.last_login and user.last_login.isoformat(),
    }
    return json.dumps(account, indent=2, ensure_ascii=False) + "\n"


def _parts(user: User) -> list[DownloadPart]:
    photos, sizes = [], []
    card, close_ups = None, 0
    rows = ItemPhoto.objects.filter(item__user=user).order_by("item", "pk")
    for pk, side, added, size, permanent_id in rows.values_list(
        "pk", "side", "created_at", "size", "item__permanent_id"
    ):
        if permanent_id != card:
            card, close_ups = permanent_id, 0
        is_close_up = side == PhotoSide.OTHER
        close_ups += is_close_up
        photos.append(PhotoFile(pk, rules.photo_name(card, None if is_close_up else side, close_ups), added))
        sizes.append(size)
    parts, start = [], 0
    for count in rules.split_photos(sizes):
        these = slice(start, start + count)
        parts.append(DownloadPart(photos[these], sum(sizes[these])))
        start += count
    return parts


def accounts_to_delete_again() -> list[User]:
    """Accounts that are in the database, although they were deleted. Only an old backup can bring them back."""
    store = photo_store()
    deleted = store.files(DELETED) if store else {}
    users = User.objects.filter(pk__in={owner(name) for name in deleted}).order_by("pk")
    # A new account can get the number of a deleted one after a backup is put back, but not the time it was made.
    return [user for user in users if deleted_name(user.pk, user.created_at) in deleted]


def never_confirmed(now: datetime) -> QuerySet[User]:
    """Accounts that someone signed up for and never used. Not one that an admin made or closed."""
    addresses = EmailAddress.objects.filter(user=OuterRef("pk"))
    return User.objects.filter(
        # Signing up always saves an address. createsuperuser doesn't.
        Exists(addresses),
        ~Exists(addresses.filter(verified=True)),
        created_at__lt=now - timedelta(days=rules.UNCONFIRMED_DAYS),
        last_login=None,
        is_active=True,
    ).exclude(role=Role.ADMIN)
