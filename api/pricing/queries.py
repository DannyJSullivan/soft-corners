"""Every read of prices. A user's own prices are only ever given to that user."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import OuterRef, Q, QuerySet
from django.db.models.lookups import IsNull

from accounts.models import User
from catalog.queries import Option
from catalog.rules import grade_name
from pricing.models import PricePoint
from pricing.rules import site_name


def newest_sale(owner: str, variant: str, grade: str) -> QuerySet[PricePoint]:
    """The sale that sets a card's value: the newest one its owner saved for that version and grade, and never
    for another. For a subquery, whose outer rows have these three fields."""
    same_grade = Q(grade=OuterRef(grade)) | Q(Q(grade=None), IsNull(OuterRef(grade), True))
    prices = PricePoint.objects.filter(same_grade, owner=OuterRef(owner), variant=OuterRef(variant))
    return prices.order_by("-as_of", "-pk")[:1]


@dataclass(frozen=True)
class SavedSale:
    id: int
    version_id: int
    grade: Option | None  # None = raw
    price: Decimal
    sold_on: date
    url: str | None
    site: str | None


def saved_sales(user: User, card_id: int) -> list[SavedSale]:
    """The sales that this user saved for any version of a card, newest first."""
    prices = PricePoint.objects.filter(owner=user, variant__card=card_id).select_related("grade__grader")
    return [
        SavedSale(
            id=price.pk,
            version_id=price.variant_id,
            grade=price.grade and Option(price.grade_id, grade_name(price.grade.grader.code, price.grade.label)),
            price=price.price,
            sold_on=price.as_of,
            url=price.source_url,
            site=price.source_url and site_name(price.source_url),
        )
        for price in prices.order_by("-as_of", "-pk")
    ]
