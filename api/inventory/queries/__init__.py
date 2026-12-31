"""Every read of what people own. Each one looks only at the rows of the user it is given, except the nightly
totals and an admin's search for a photo."""

from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.postgres.aggregates import ArrayAgg
from django.db.models import (
    BooleanField,
    Case,
    Count,
    Exists,
    ExpressionWrapper,
    F,
    IntegerField,
    Max,
    Min,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.models import COUNT_GRADING_FEES, User
from catalog.models import CardPerson, CardTeam, GraderGrade
from catalog.queries import CardInfo, Option, Version, get_versions
from catalog.rules import grade_name, plain_words, slab_url
from inventory.models import Condition, Inventory, InventoryItem, InventoryValue, ItemPhoto, PhotoSide, Purchase
from inventory.ports import PhotoStore, photo_store
from inventory.rules import (
    CARD,
    CONDITION_HINTS,
    Column,
    Screen,
    arrange,
    columns_preference,
    not_given,
    serial_text,
    sku_order,
    sku_text,
)
from inventory.rules.photos import LONG_SIDE, MOST_BYTES, MOST_PHOTOS, SMALL_SIDE, file_names, key_in
from people.models import Team
from people.queries import norm
from pricing.queries import newest_sale
from shared.errors import NotFound, Refused

PAGE_SIZES = {"table": 50, "binder": 9}  # lines, not copies. A binder page has nine pockets.
GRADED, RAW = "graded", "raw"
UNSOLD, SOLD = Q(sold_on__isnull=True), Q(sold_on__isnull=False)
SHOWS = {"owned": UNSOLD, "sold": SOLD, "all": Q()}  # what the "Show" filter offers
CHART_DAYS = timedelta(days=365)
MOST_PURCHASES = 100  # to pick from

NO_PURCHASE = "There is no such purchase."
NO_ITEM = "One of these cards is not in your inventories."


def _owned(user: User, show: str = "owned") -> QuerySet[InventoryItem]:
    """The cards this user has. A sold one is only there when it is asked for."""
    return InventoryItem.objects.filter(SHOWS[show], user=user)


def _valued(items: QuerySet[InventoryItem]) -> QuerySet[InventoryItem]:
    """What each card is worth and since when: the owner's estimate, or else the newest sale they saved for
    that version and grade. Null = no price, or sold."""
    sale = newest_sale(owner="user", variant="variant", grade="grade")
    return items.annotate(
        value=Case(When(UNSOLD, then=Coalesce("value_override", Subquery(sale.values("price"))))),
        valued_on=Case(When(UNSOLD, then=Coalesce("value_override_on", Subquery(sale.values("as_of"))))),
    )


def _costed(items: QuerySet[InventoryItem]) -> QuerySet[InventoryItem]:
    """What each card cost, with its grading fee unless its owner leaves those out, and what was left of the sale
    after that. Null = not known."""
    without_fees = Q(**{f"user__preferences__{COUNT_GRADING_FEES}": False})
    return items.annotate(
        paid=Case(
            When(without_fees, then=F("purchase_price")),
            default=F("purchase_price") + Coalesce("grading_cost", Decimal(0)),
        ),
        profit=F("sold_price") - Coalesce("selling_costs", Decimal(0)) - F("paid"),
    )


_NOT_PRICED = Count("pk", filter=UNSOLD & Q(value__isnull=True))
_NO_PROFIT = Count("pk", filter=SOLD & Q(profit__isnull=True))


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
    hint: str


@dataclass(frozen=True)
class Overview:
    inventories: list[InventorySummary]
    places: list[str]  # everywhere this user keeps cards, to pick from
    columns: list[Column]
    phone_columns: list[Column]
    conditions: list[ConditionOption]
    takes_photos: bool


def get_overview(user: User) -> Overview:
    copies = Count("inventoryitem", filter=Q(inventoryitem__sold_on__isnull=True))
    inventories = Inventory.objects.filter(user=user).annotate(copies=copies).order_by("pk")
    places = _owned(user).exclude(storage_location=None).values_list("storage_location", flat=True)
    return Overview(
        inventories=[InventorySummary(*row) for row in inventories.values_list("pk", "name", "copies")],
        places=list(places.distinct().order_by("storage_location")),
        columns=_columns(user, Screen.DESKTOP),
        phone_columns=_columns(user, Screen.PHONE),
        conditions=[ConditionOption(value, value.label.capitalize(), CONDITION_HINTS[value]) for value in Condition],
        takes_photos=photo_store() is not None,
    )


def _columns(user: User, screen: Screen) -> list[Column]:
    return arrange(user.preferences.get(columns_preference(screen)), screen)


@dataclass(frozen=True)
class OwnedVersion:
    card_id: int
    version_id: int
    copies: int
    value: Decimal | None  # of the copies that have a price
    unpriced: int


def owned_versions(user: User, card_ids: Collection[int]) -> list[OwnedVersion]:
    """What this user has of each version of these cards, in all of their inventories."""
    items = _valued(_owned(user).filter(variant__card__in=card_ids))
    rows = items.values_list("variant__card", "variant").annotate(Count("pk"), Sum("value"), unpriced=_NOT_PRICED)
    return [OwnedVersion(*row) for row in rows.order_by("variant")]


@dataclass(frozen=True)
class OwnedCard:
    card: CardInfo
    version: Version
    copies: int


def player_cards(user: User, person_id: int) -> list[OwnedCard]:
    """Each version this user has with a player on it, in all of their inventories. The newest release comes first."""
    on_card = CardPerson.objects.filter(card=OuterRef("variant__card"), person=person_id)
    order = (F("variant__card__set__release__year").desc(), *_NUMBER[1:], "variant__parallel__sort_order", "variant")
    copies = dict(
        _owned(user).filter(Exists(on_card)).order_by(*order).values_list("variant").annotate(Count("pk"))
    )
    versions = get_versions(copies) if copies else {}
    return [OwnedCard(*versions[pk], copies=count) for pk, count in copies.items()]


# --- one inventory ---------------------------------------------------------------------


@dataclass(frozen=True)
class ItemFilters:
    find: str = ""
    team: int | None = None
    set: int | None = None
    parallel: str | None = None
    show: str = "owned"  # one of SHOWS
    grade: int | str | None = None  # GRADED, RAW or the ID of one grade
    sort: str = CARD  # a column, with "-" in front for the other way round
    view: str = "table"  # one of PAGE_SIZES
    page: int = 1


@dataclass(frozen=True)
class PurchaseSummary:
    id: int
    purchased_on: date | None
    source: str | None
    total_cost: Decimal | None
    cards: int


@dataclass(frozen=True)
class Item:
    """One physical card."""

    id: int
    sku: str | None
    serial_number: int | None
    cert_number: str | None
    slab_url: str | None
    notes: str | None
    value: Decimal | None
    valued_on: date | None
    is_estimate: bool  # True = the value is the user's own. False = it comes from a sale, or there is none
    grading_cost: Decimal | None
    paid: Decimal | None  # with the grading cost, if the user counts those
    purchase: PurchaseSummary | None
    sold_on: date | None
    sold_price: Decimal | None
    selling_costs: Decimal | None
    profit: Decimal | None
    photos: int
    picture: str | None  # a small one: its front, or else its first photo. The link stops working after a while


@dataclass(frozen=True)
class Line:
    """The copies that share an inventory, a version, a condition or grade, and a place. Sold copies have a line
    of their own, without a place."""

    inventory_id: int
    card: CardInfo
    version: Version
    condition: Condition | None
    grade: Option | None
    has_slab_pages: bool  # False = the company only has a page where the number is typed in
    place: str | None
    is_sold: bool
    copies: int
    value: Decimal | None  # of the copies that have a price
    unpriced: int
    paid: Decimal | None  # for the copies whose cost is known
    without_cost: int
    sold_price: Decimal | None
    profit: Decimal | None  # on the sold copies whose cost is known
    without_profit: int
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
    copies: int  # in the whole inventory, like the other totals, and without the sold ones
    players: int
    value: Decimal | None  # of the cards that have a price
    unpriced: int
    paid: Decimal | None  # for the cards whose cost is known
    without_cost: int
    sold: int  # how many cards
    sold_price: Decimal | None  # for all of them, before fees
    profit: Decimal | None  # on the sold cards whose cost is known
    without_profit: int
    found: int  # copies that fit the filters
    page_count: int
    lines: list[Line]
    options: ItemOptions


def get_inventory(user: User, inventory_id: int, filters: ItemFilters) -> InventoryPage:
    """One page of the lines that fit. The number of queries is the same however many cards there are."""
    unsold = Q(inventoryitem__sold_on__isnull=True)
    sold = Q(inventoryitem__sold_on__isnull=False)
    person = "inventoryitem__variant__card__cardperson__person"
    inventory = (
        Inventory.objects.filter(user=user, pk=inventory_id)
        .annotate(
            copies=Count("inventoryitem", filter=unsold, distinct=True),
            players=Count(person, filter=unsold, distinct=True),
            sold=Count("inventoryitem", filter=sold, distinct=True),
        )
        .first()
    )
    if inventory is None:
        raise NotFound("There is no such inventory.")
    money = _costed(_valued(_owned(user, "all").filter(inventory=inventory))).aggregate(
        worth=Sum("value"),
        unpriced=_NOT_PRICED,
        cost=Sum("paid", filter=UNSOLD),
        without_cost=Count("pk", filter=UNSOLD & Q(paid__isnull=True)),
        sold_for=Sum("sold_price"),
        gained=Sum("profit"),
        without_profit=_NO_PROFIT,
    )
    everything = _owned(user, filters.show).filter(inventory=inventory)
    lines = _lines(_that_fit(everything, filters))
    totals = lines.aggregate(lines=Count("*"), copies_found=Sum("copies"))
    size = PAGE_SIZES[filters.view]
    start = (filters.page - 1) * size
    page = lines.order_by(*_order(filters.sort))[start : start + size] if start < totals["lines"] else []
    return InventoryPage(
        id=inventory.pk,
        name=inventory.name,
        copies=inventory.copies,
        players=inventory.players,
        value=money["worth"],
        unpriced=money["unpriced"],
        paid=money["cost"],
        without_cost=money["without_cost"],
        sold=inventory.sold,
        sold_price=money["sold_for"],
        profit=money["gained"],
        without_profit=money["without_profit"],
        found=totals["copies_found"] or 0,
        page_count=-(-totals["lines"] // size),
        lines=_describe(user, list(page)),
        options=_options(everything),
    )


def owned_lines(user: User, card_id: int) -> list[Line]:
    """This user's copies of every version of a card, in all of their inventories, and then the ones they sold."""
    lines = _lines(_owned(user, "all").filter(variant__card=card_id))
    return _describe(user, list(lines.order_by("is_sold", *_LINE)))


_LINE = ("variant_id", "condition", "grade_id", "inventory_id", "place", "is_sold")


def _lines(items: QuerySet[InventoryItem]) -> QuerySet:
    items = _costed(_valued(items)).annotate(
        place=Case(When(UNSOLD, then=F("storage_location"))),  # a sold card isn't kept there anymore
        is_sold=ExpressionWrapper(SOLD, output_field=BooleanField()),
    )
    return items.values(*_LINE).annotate(
        copies=Count("pk"),
        ids=ArrayAgg("pk"),
        first_sku=Min(norm("sku")),
        first_serial=Min("serial_number"),
        first_bought=Min("purchase__purchased_on"),
        last_sold=Max("sold_on"),
        worth=Sum("value"),
        cost=Sum("paid"),
        gained=Sum("profit"),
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
    "value": (F("worth"),),
    "place": (norm("place"),),
    "serial": (F("first_serial"),),
    "team": (norm(_TEAM),),
    "bought": (F("first_bought"),),
    "paid": (F("cost"),),
    "sold": (F("last_sold"),),
    "profit": (F("gained"),),
}


def _order(sort: str) -> list:
    """The column that was asked for, then the name and number. What is empty comes last either way."""
    down = sort.startswith("-")
    asked = [(by.desc if down else by.asc)(nulls_last=True) for by in SORTS[sort.removeprefix("-")]]
    rest = [by.asc(nulls_last=True) for by in (_NAME, *_NUMBER)]
    return [*asked, *rest, *_LINE]


def _describe(user: User, lines: list[dict]) -> list[Line]:
    ids = [pk for line in lines for pk in line["ids"]]
    found = _costed(_valued(_owned(user, "all"))).annotate(bought_with=_cards_in("purchase"))
    found = found.filter(pk__in=ids).select_related("grade__grader", "purchase") if ids else ()
    items = {item.pk: item for item in found}
    versions = get_versions({line["variant_id"] for line in lines}) if lines else {}
    store = photo_store()
    photos = _photo_keys(ids) if store and ids else {}
    described = []
    for line in lines:
        # A copy that was removed a moment ago is in the line, and no longer among the items.
        copies = sorted((items[pk] for pk in line["ids"] if pk in items), key=lambda i: (sku_order(i.sku), i.pk))
        if not copies:
            continue
        card, version = versions[line["variant_id"]]
        grade = copies[0].grade
        is_sold = line["is_sold"]
        values, costs, sales, profits = (
            [amount for item in copies if (amount := getattr(item, name)) is not None]
            for name in ("value", "paid", "sold_price", "profit")
        )
        described.append(
            Line(
                inventory_id=line["inventory_id"],
                card=card,
                version=version,
                condition=line["condition"] and Condition(line["condition"]),
                grade=Option(grade.pk, grade_name(grade.grader.code, grade.label)) if grade else None,
                has_slab_pages=bool(grade and grade.grader.cert_url),
                place=line["place"],
                is_sold=is_sold,
                copies=len(copies),
                value=sum(values) if values else None,
                unpriced=0 if is_sold else len(copies) - len(values),
                paid=sum(costs) if costs else None,
                without_cost=len(copies) - len(costs),
                sold_price=sum(sales) if sales else None,
                profit=sum(profits) if profits else None,
                without_profit=len(copies) - len(profits) if is_sold else 0,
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
                        value=item.value,
                        valued_on=item.valued_on,
                        is_estimate=item.value_override is not None and not is_sold,
                        grading_cost=item.grading_cost,
                        paid=item.paid,
                        purchase=item.purchase and _summary(item.purchase, item.bought_with),
                        sold_on=item.sold_on,
                        sold_price=item.sold_price,
                        selling_costs=item.selling_costs,
                        profit=item.profit,
                        photos=len(keys := photos.get(item.pk, ())),
                        picture=store.link(file_names(keys[0])[1]) if keys else None,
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


# --- photos ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Photo:
    id: int
    side: PhotoSide
    url: str  # both links stop working after a while
    small_url: str


@dataclass(frozen=True)
class PhotoLimits:
    photos: int  # of one card
    long_side: int  # pixels
    small_side: int
    bytes: int  # of one file


@dataclass(frozen=True)
class CardPhotos:
    photos: list[Photo]  # the front, the back, then the close-ups
    limits: PhotoLimits


def needed_store() -> PhotoStore:
    store = photo_store()
    if store is None:
        raise Refused("This site doesn’t take photos yet.")
    return store


def find_photo(file: str) -> ItemPhoto:
    """Anyone's photo, by the name of one of its files or a link to it. Only for an admin's command."""
    photo = ItemPhoto.objects.filter(storage_key=key_in(file)).select_related("item__user").first()
    if photo is None:
        raise NotFound("No card has this photo. Give the name of its file, such as photos/12/0a1b2c.jpg.")
    return photo


def get_photos(user: User, item_id: int) -> CardPhotos:
    """The photos of one physical card, sold or not."""
    store = needed_store()
    if not _owned(user, "all").filter(pk=item_id).exists():
        raise NotFound(NO_ITEM)
    photos = []
    for photo in _in_order(ItemPhoto.objects.filter(item=item_id)):
        large, small = file_names(photo.storage_key)
        photos.append(Photo(photo.pk, PhotoSide(photo.side), store.link(large), store.link(small)))
    return CardPhotos(photos, PhotoLimits(MOST_PHOTOS, LONG_SIDE, SMALL_SIDE, MOST_BYTES))


def _in_order(photos: QuerySet[ItemPhoto]) -> QuerySet[ItemPhoto]:
    sides = Case(*(When(side=side, then=n) for n, side in enumerate(PhotoSide)), output_field=IntegerField())
    return photos.order_by(sides, "pk")


def _photo_keys(item_ids: Collection[int]) -> dict[int, list[str]]:
    keys = defaultdict(list)
    for item, key in _in_order(ItemPhoto.objects.filter(item__in=item_ids)).values_list("item", "storage_key"):
        keys[item].append(key)
    return keys


# --- purchases -------------------------------------------------------------------------


@dataclass(frozen=True)
class PurchasedCard:
    item_id: int
    card: CardInfo
    version: Version
    sku: str | None
    is_sold: bool
    share: Decimal | None  # without a grading cost
    is_typed: bool  # False = an even split of what the typed shares leave


@dataclass(frozen=True)
class PurchasePage:
    id: int
    purchased_on: date | None
    source: str | None
    total_cost: Decimal | None
    not_given: Decimal | None  # the part of the total that no card has
    cards: list[PurchasedCard]


def _cards_in(purchase: str) -> Subquery:
    """How many cards a purchase has. `purchase` is the field of the outer row that names it."""
    cards = InventoryItem.objects.filter(purchase=OuterRef(purchase)).order_by().values("purchase")
    return Coalesce(Subquery(cards.annotate(cards=Count("pk")).values("cards")), 0)


def _summary(purchase: Purchase, cards: int) -> PurchaseSummary:
    return PurchaseSummary(purchase.pk, purchase.purchased_on, purchase.source, purchase.total_cost, cards)


def get_purchases(user: User) -> list[PurchaseSummary]:
    """The purchases that a card can join, the last one entered first."""
    found = Purchase.objects.filter(user=user).annotate(cards=_cards_in("pk")).order_by("-pk")
    return [_summary(purchase, purchase.cards) for purchase in found[:MOST_PURCHASES]]


def get_purchase(user: User, purchase_id: int) -> PurchasePage:
    """One purchase, and what each of its cards cost, whichever inventory they are in."""
    purchase = Purchase.objects.filter(user=user, pk=purchase_id).first()
    if purchase is None:
        raise NotFound(NO_PURCHASE)
    items = list(_owned(user, "all").filter(purchase=purchase).order_by("pk"))
    versions = get_versions({item.variant_id for item in items})
    total = purchase.total_cost
    return PurchasePage(
        id=purchase.pk,
        purchased_on=purchase.purchased_on,
        source=purchase.source,
        total_cost=total,
        not_given=None if total is None else not_given(total, (item.purchase_price for item in items)),
        cards=[
            PurchasedCard(
                item_id=item.pk,
                card=versions[item.variant_id][0],
                version=versions[item.variant_id][1],
                sku=item.sku,
                is_sold=item.sold_on is not None,
                share=item.purchase_price,
                is_typed=item.purchase_price_typed,
            )
            for item in items
        ],
    )


# --- value over time -------------------------------------------------------------------


@dataclass(frozen=True)
class DailyValue:
    day: date
    value: Decimal
    unpriced: int


def daily_values(user: User, inventory_id: int) -> list[DailyValue]:
    """What an inventory was worth each night of the last year, oldest first. A night without any price is left out."""
    if not Inventory.objects.filter(user=user, pk=inventory_id).exists():
        raise NotFound("There is no such inventory.")
    nights = InventoryValue.objects.filter(
        inventory=inventory_id, as_of__gt=timezone.now().date() - CHART_DAYS, priced_items__gt=0
    )
    return [DailyValue(*row) for row in nights.order_by("as_of").values_list("as_of", "market_value", "unpriced_items")]


def values_now() -> QuerySet:
    """What every inventory of every user is worth, in the fields of InventoryValue. Only for the nightly job."""
    items = _costed(_valued(InventoryItem.objects.filter(UNSOLD))).values("inventory_id")
    return items.annotate(
        market_value=Coalesce(Sum("value"), Decimal(0)),
        cost_basis=Coalesce(Sum("paid"), Decimal(0)),
        priced_items=Count("value"),
        unpriced_items=_NOT_PRICED,
    ).order_by("inventory_id")
