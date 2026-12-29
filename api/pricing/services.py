"""Every write to prices."""

from datetime import date
from decimal import Decimal

from django.utils import timezone

from accounts.models import User
from catalog.models import GraderGrade
from catalog.queries import get_versions
from pricing.models import MANUAL, PricePoint, PriceSource
from shared.dates import is_future
from shared.errors import NotFound, Refused


def save_sale(
    user: User, version_id: int, grade_id: int | None, price: Decimal, sold_on: date, url: str | None
) -> None:
    """Saves a sale that this user looked up. Only they can see it."""
    if version_id not in get_versions([version_id]):
        raise NotFound("There is no such version of a card.")
    if grade_id and not GraderGrade.objects.filter(pk=grade_id).exists():
        raise Refused("There is no such grade.")
    if is_future(sold_on, timezone.now()):
        raise Refused("That day hasn’t come yet.")
    PricePoint.objects.create(
        owner=user,
        source=PriceSource.objects.get(code=MANUAL),
        variant_id=version_id,
        grade_id=grade_id,
        price=price,
        as_of=sold_on,
        source_url=url,
    )


def remove_sale(user: User, sale_id: int) -> None:
    if not PricePoint.objects.filter(owner=user, pk=sale_id).delete()[0]:
        raise NotFound("There is no such sale.")
