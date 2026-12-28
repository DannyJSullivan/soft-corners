from catalog.models import Manufacturer, Release
from catalog.rules import slug


def has_release(name: str) -> bool:
    return Release.objects.filter(key=slug(name)).exists()


def maker_names() -> list[str]:
    return list(Manufacturer.objects.order_by("name").values_list("name", flat=True))
