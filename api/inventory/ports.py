"""The shape of data that the inventory accepts."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CardSale:
    """One price for one card, or for several that were sold together."""

    items: Sequence[int]
    price: Decimal
    costs: Decimal | None  # fees and shipping
