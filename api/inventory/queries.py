"""Every read of what people own. Each one looks only at the rows of the user it is given."""

from collections.abc import Collection
from dataclasses import dataclass

from django.contrib.postgres.aggregates import ArrayAgg
from django.db.models import Case, Count, Exists, F, IntegerField, Min, OuterRef, Q, QuerySet, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce

from accounts.models import User
from catalog.models import CardPerson, CardTeam, GraderGrade
from catalog.queries import CardInfo, Option, Version, get_versions
from catalog.rules import grade_name, plain_words, slab_url
from inventory.models import Condition, Inventory, InventoryItem
from inventory.rules import CARD, Column, Screen, arrange, columns_preference, serial_text, sku_order, sku_text
from people.models import Team
from people.queries import norm
from shared.errors import NotFound

PAGE_SIZES = {"table": 50, "binder": 9}  # lines, not copies. A binder page has nine pockets.
GRADED, RAW = "graded", "raw"
UNSOLD = Q(sold_on__isnull=True)


def _owned(user: User) -> QuerySet[InventoryItem]:
    return InventoryItem.objects.filter(UNSOLD, user=user)


# --- what every inventory page needs ---------------------------------------------------


@dataclass(frozen=True)
class InventorySummary:
    id: int
    name: str
    copies: int


@dataclass(frozen=True)
class ConditionOption:
    value: Condition
    label: str


@dataclass(frozen=True)
class Overview:
    inventories: list[InventorySummary]
    places: list[str]  # everywhere this user keeps cards, to pick from
    columns: list[Column]
    phone_columns: list[Column]
    conditions: list[ConditionOption]


def get_overview(user: User) -> Overview:
    copies = Count("inventoryitem", filter=Q(inventoryitem__sold_on__isnull=True))
    inventories = Inventory.objects.filter(user=user).annotate(copies=copies).order_by("pk")
    places = _owned(user).exclude(storage_location=None).values_list("storage_location", flat=True)
    return Overview(
        inventories=[InventorySummary(*row) for row in inventories.values_list("pk", "name", "copies")],
        places=list(places.distinct().order_by("storage_location")),
        columns=_columns(user, Screen.DESKTOP),
        phone_columns=_columns(user, Screen.PHONE),
        conditions=[ConditionOption(value, value.label.capitalize()) for value in Condition],
    )


def _columns(user: User, screen: Screen) -> list[Column]:
    return arrange(user.preferences.get(columns_preference(screen)), screen)


@dataclass(frozen=True)
class OwnedVersion:
    card_id: int
    version_id: int
    copies: int


def owned_versions(user: User, card_ids: Collection[int]) -> list[OwnedVersion]:
    """How many copies this user has of each version of these cards, in all of their inventories."""
    rows = _owned(user).filter(variant__card__in=card_ids).values_list("variant__card", "variant")
    return [OwnedVersion(*row) for row in rows.annotate(Count("pk")).order_by("variant")]


# --- one inventory ---------------------------------------------------------------------


@dataclass(frozen=True)
class ItemFilters:
    find: str = ""
    team: int | None = None
    set: int | None = None
    parallel: str | None = None
    grade: int | str | None = None  # GRADED, RAW or the ID of one grade
    sort: str = CARD  # a column, with "-" in front for the other way round
    view: str = "table"  # one of PAGE_SIZES
    page: int = 1


@dataclass(frozen=True)
class Item:
    """One physical card."""

    id: int
    sku: str | None
    serial_number: int | None
    cert_number: str | None
    slab_url: str | None
    notes: str | None


@dataclass(frozen=True)
class Line:
    """The copies that share a version, a condition or grade, and a place."""

    card: CardInfo
    version: Version
    condition: Condition | None
    grade: Option | None
    has_slab_pages: bool  # False = the company only has a page where the number is typed in
    place: str | None
    copies: int
    skus: str
    serials: str
    items: list[Item]


@dataclass(frozen=True)
class SetOption:
    id: int
    name: str
    release_name: str


@dataclass(frozen=True)
class ParallelOption:
    name: str
    is_base: bool


@dataclass(frozen=True)
class ItemOptions:
    """The choices in each filter: only what this inventory has."""

    teams: list[Option]
    sets: list[SetOption]
    parallels: list[ParallelOption]
    grades: list[Option]


@dataclass(frozen=True)
class InventoryPage:
    id: int
    name: str
    copies: int  # in the whole inventory
    players: int
    found: int  # copies that fit the filters
    page_count: int
    lines: list[Line]
    options: ItemOptions


def get_inventory(user: User, inventory_id: int, filters: ItemFilters) -> InventoryPage:
    """One page of the lines that fit. The number of queries is the same however many cards there are."""
    unsold = Q(inventoryitem__sold_on__isnull=True)
    person = "inventoryitem__variant__card__cardperson__person"
    inventory = (
        Inventory.objects.filter(user=user, pk=inventory_id)
        .annotate(
            copies=Count("inventoryitem", filter=unsold, distinct=True),
            players=Count(person, filter=unsold, distinct=True),
        )
        .first()
    )
    if inventory is None:
        raise NotFound("There is no such inventory.")
    everything = _owned(user).filter(inventory=inventory)
    lines = (
        _that_fit(everything, filters)
        .values("variant_id", "condition", "grade_id", "storage_location")
        .annotate(
            copies=Count("pk"),
            ids=ArrayAgg("pk"),
            first_sku=Min(norm("sku")),
            first_serial=Min("serial_number"),
        )
    )
    totals = lines.aggregate(lines=Count("*"), copies_found=Sum("copies"))
    size = PAGE_SIZES[filters.view]
    start = (filters.page - 1) * size
    page = lines.order_by(*_order(filters.sort))[start : start + size] if start < totals["lines"] else []
    return InventoryPage(
        id=inventory.pk,
        name=inventory.name,
        copies=inventory.copies,
        players=inventory.players,
        found=totals["copies_found"] or 0,
        page_count=-(-totals["lines"] // size),
        lines=_describe(user, list(page)),
        options=_options(everything),
    )


def _that_fit(items: QuerySet[InventoryItem], filters: ItemFilters) -> QuerySet[InventoryItem]:
    # Each word can be part of the SKU, or of what the card or its parallel says.
    for typed in filters.find.split():
        on_card = Q()
        for word in plain_words(typed).split():
            plain = norm(Value(word))
            on_card &= Q(variant__card__cardsearch__doc__contains=plain) | Q(parallel_name__contains=plain)
        fits = Q(sku__icontains=typed)
        items = items.annotate(parallel_name=norm("variant__parallel__name")).filter(fits | on_card if on_card else fits)
    if filters.team:
        items = items.filter(Exists(CardTeam.objects.filter(card=OuterRef("variant__card"), team=filters.team)))
    if filters.set:
        items = items.filter(variant__set=filters.set)
    if filters.parallel:
        items = items.filter(variant__parallel__name=filters.parallel)
    if filters.grade in (GRADED, RAW):
        items = items.filter(grade__isnull=filters.grade == RAW)
    elif filters.grade:
        items = items.filter(grade=filters.grade)
    return items


def _first(rows: QuerySet, field: str) -> Subquery:
    return Subquery(rows.filter(card=OuterRef("variant__card")).values(field)[:1])


_TEAM = _first(CardTeam.objects.order_by("pk"), "team__name")
_NAME = norm(Coalesce(_first(CardPerson.objects.order_by("position"), "printed_name"), _TEAM, "variant__card__title"))
_NUMBER = (
    F("variant__card__set__release__year"),
    F("variant__card__set__release"),
    F("variant__set"),
    F("variant__card__number_sort"),
    F("variant__card__number"),
)
_CONDITIONS = Case(*(When(Q(condition=value), then=n) for n, value in enumerate(Condition)), output_field=IntegerField())
# What each column sorts by.
SORTS = {
    CARD: (_NAME,),
    "number": _NUMBER,
    "parallel": (Case(When(variant__parallel__is_base=True, then=0), default=1), norm("variant__parallel__name")),
    "sku": (F("first_sku"),),
    "condition": (F("grade__grader__sort_order"), F("grade__sort_order"), _CONDITIONS),
    "copies": (F("copies"),),
    "place": (norm("storage_location"),),
    "serial": (F("first_serial"),),
    "team": (norm(_TEAM),),
}


def _order(sort: str) -> list:
    """The column that was asked for, then the name and number. What is empty comes last either way."""
    down = sort.startswith("-")
    asked = [(by.desc if down else by.asc)(nulls_last=True) for by in SORTS[sort.removeprefix("-")]]
    rest = [by.asc(nulls_last=True) for by in (_NAME, *_NUMBER)]
    return [*asked, *rest, "variant_id", "condition", "grade_id", "storage_location"]


def _describe(user: User, lines: list[dict]) -> list[Line]:
    ids = [pk for line in lines for pk in line["ids"]]
    items = {
        item.pk: item for item in _owned(user).filter(pk__in=ids).select_related("grade__grader")
    } if ids else {}  # fmt: skip
    versions = get_versions({line["variant_id"] for line in lines}) if lines else {}
    described = []
    for line in lines:
        # A copy that was removed a moment ago is in the line, and no longer among the items.
        copies = sorted((items[pk] for pk in line["ids"] if pk in items), key=lambda i: (sku_order(i.sku), i.pk))
        if not copies:
            continue
        card, version = versions[line["variant_id"]]
        grade = copies[0].grade
        described.append(
            Line(
                card=card,
                version=version,
                condition=line["condition"] and Condition(line["condition"]),
                grade=Option(grade.pk, grade_name(grade.grader.code, grade.label)) if grade else None,
                has_slab_pages=bool(grade and grade.grader.cert_url),
                place=line["storage_location"],
                copies=len(copies),
                skus=sku_text(item.sku for item in copies),
                serials=serial_text((item.serial_number for item in copies), version.print_run),
                items=[
                    Item(
                        id=item.pk,
                        sku=item.sku,
                        serial_number=item.serial_number,
                        cert_number=item.cert_number,
                        slab_url=slab_url(grade.grader.cert_url, grade.grader.cert_page_url, item.cert_number)
                        if grade and item.cert_number
                        else None,
                        notes=item.notes,
                    )
                    for item in copies
                ],
            )
        )
    return described


def _options(items: QuerySet[InventoryItem]) -> ItemOptions:
    sets, parallels = {}, {}
    of_set = ("variant__set", "variant__set__name", "variant__set__release__name")
    of_parallel = ("variant__parallel__name", "variant__parallel__is_base")
    newest_first = ("-variant__set__release__year", "variant__set__release__name", "variant__set")
    rows = items.values_list(*of_set, *of_parallel, "variant__set__release__year")
    for *card_set, parallel, is_base, _ in rows.order_by(*newest_first).distinct():
        sets[card_set[0]] = SetOption(*card_set)
        parallels[parallel] = ParallelOption(parallel, is_base)
    teams = Team.objects.filter(Exists(items.filter(variant__card__cardteam__team=OuterRef("pk"))))
    grades = GraderGrade.objects.filter(Exists(items.filter(grade=OuterRef("pk"))))
    grades = grades.order_by("grader__sort_order", "sort_order").values_list("pk", "grader__code", "label")
    return ItemOptions(
        teams=[Option(*row) for row in teams.order_by("name", "pk").values_list("pk", "name")],
        sets=list(sets.values()),
        parallels=sorted(parallels.values(), key=lambda p: (not p.is_base, p.name.casefold())),
        grades=[Option(pk, grade_name(code, label)) for pk, code, label in grades],
    )
