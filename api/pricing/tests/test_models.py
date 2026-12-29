import datetime

from conftest import refused_by
from pricing.models import PricePoint, PriceSource


def test_one_shared_price_per_card_grade_source_and_day(base, user):
    # Raw cards have no grade and shared prices have no owner, so this also tests empty values.
    price = {
        "variant": base.variant,
        "source": PriceSource.objects.create(code="test"),
        "as_of": datetime.date(2026, 6, 14),
        "price": 5,
    }
    PricePoint.objects.create(**price)
    # A user can save as many sales of a day as they find.
    PricePoint.objects.create(**price, owner=user)
    PricePoint.objects.create(**price, owner=user)

    with refused_by("price_point_key"):
        PricePoint.objects.create(**price)
    with refused_by("price_point_price_check"):
        PricePoint.objects.update(price=-1)
