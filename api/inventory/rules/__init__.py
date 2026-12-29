"""Which columns the inventory has, what each condition means, how an amount is split across cards, and how the
details of a card are read and written out."""

import re
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

MOST_COPIES = 100  # that can be added at once
# The longest text in a field, in characters.
NAME_LENGTH = 60  # of an inventory
TEXT_LENGTH = 100
NOTES_LENGTH = 2000

# Why a card can't be saved, whether someone typed it or a file has it.
FUTURE_DAY = "That day hasn’t come yet."
NOT_GRADED = "Only a graded card has a slab number."
GRADED_AND_RAW = "A card is graded or raw, not both."


def sku_taken(sku: str) -> str:
    return f"You already have a card with the SKU {sku}."


def serial_too_high(serial: int, print_run: int) -> str:
    return f"Only {print_run} of these were made, so the serial number can’t be {serial}."


def one_line(text: str) -> str:
    """Without the spaces around it, and with one space where there were several, or a line break."""
    return " ".join(text.replace("\0", "").split())


def many_lines(text: str) -> str:
    return text.replace("\0", "").strip()


# --- columns ---------------------------------------------------------------------------


class Screen(StrEnum):
    DESKTOP = "desktop"
    PHONE = "phone"


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    shown: bool


CARD = "card"  # always there and always first, so it isn't one of the choices
COLUMNS = {
    "number": "Number and set",
    "parallel": "Parallel",
    "sku": "SKU",
    "condition": "Condition",
    "copies": "Copies",
    "value": "Value",
    "place": "Kept in",
    "serial": "Serial",
    "team": "Team",
    "bought": "Bought",
    "paid": "Paid",
    "sold": "Sold",
    "profit": "Profit",
}
# What each kind of screen shows until the user chooses. A phone has the number under the name, the copies
# beside it, and no money.
FIRST_COLUMNS = {
    Screen.DESKTOP: ("number", "parallel", "sku", "condition", "copies", "value", "place"),
    Screen.PHONE: ("parallel", "serial", "sku", "condition", "place"),
}


def columns_preference(screen: Screen) -> str:
    """The preference that holds the chosen columns. Computers and phones each have their own."""
    return f"{screen}_columns"


def arrange(chosen: Collection[str] | None, screen: Screen) -> list[Column]:
    """Every column, with the ones a user chose first and in their order. None = they never chose."""
    if chosen is None:
        chosen = FIRST_COLUMNS[screen]
    first = [key for key in dict.fromkeys(chosen) if key in COLUMNS]
    rest = [key for key in COLUMNS if key not in first]
    return [Column(key, COLUMNS[key], key in first) for key in (*first, *rest)]


# --- conditions and grades -------------------------------------------------------------

# Every value of models.Condition, and what to look for. The words follow PSA's scale.
CONDITION_HINTS = {
    "mint": "Four sharp corners, clean and well centered. One tiny flaw at most, like a PSA 9 or 10.",
    "near_mint": "A little wear on a corner or an edge when you look closely, like a PSA 7 or 8.",
    "excellent": "Corners that start to round, or light wear on the surface, like a PSA 5 or 6.",
    "very_good": "Rounded corners, some scuffs or one light crease, like a PSA 3 or 4.",
    "good": "Wear all over, such as scratches, stains or several creases, like a PSA 2.",
    "fair": "Heavy wear, dirt or creases, but nothing is missing, like a PSA 1.5.",
    "poor": "Badly damaged, such as a heavy crease, writing or a missing piece, like a PSA 1.",
}


def settle_grading(changes: dict) -> dict:
    """The same changes, and what follows from them: a card is graded or raw, never both, and only a graded
    card has a slab number."""
    if changes.get("grade_id"):
        return {**changes, "condition": None}
    if changes.get("condition"):
        return {**changes, "grade_id": None, "cert_number": None}
    if "grade_id" in changes:
        return {**changes, "cert_number": None}
    return changes


def settle_estimate(changes: dict, today: date) -> dict:
    """The same changes, where a user's own value always has the day it was set, and no value has no day."""
    changes = dict(changes)
    day = changes.pop("value_override_on", None)
    if "value_override" in changes:
        changes["value_override_on"] = None if changes["value_override"] is None else day or today
    return changes


# --- what a card cost, and what it sold for --------------------------------------------


def split(amount: Decimal, ways: int) -> list[Decimal]:
    """An amount in equal parts that add up to exactly that amount. The first ones get the cents left over."""
    each, left = divmod(int(amount * 100), ways)
    return [Decimal(each + (n < left)) / 100 for n in range(ways)]


def shares(total: Decimal | None, typed: Sequence[Decimal | None]) -> list[Decimal | None]:
    """What each card of a purchase cost. A share that the user typed stays as it is, and the other cards split
    what is left. Without a total, only the typed ones are known."""
    if total is None:
        return list(typed)
    others = typed.count(None)
    rest = iter(split(not_given(total, typed), others) if others else ())
    return [next(rest) if share is None else share for share in typed]


def not_given(total: Decimal, given: Iterable[Decimal | None]) -> Decimal:
    """The part of a purchase that no card has. Below zero = the cards have more than was paid."""
    return total - sum(share for share in given if share is not None)


# --- several copies on one line --------------------------------------------------------

_COUNTED = re.compile(r"(.*?)([0-9]{1,18})", re.DOTALL)


def sku_order(sku: str | None) -> tuple:
    """Sorts PD-9 before PD-10, and a card without a SKU last."""
    if sku is None:
        return (1,)
    counted = _COUNTED.fullmatch(sku)
    start, number = (counted[1], int(counted[2])) if counted else (sku, -1)
    return (0, start.casefold(), number, sku)


def _follows(sku: str, before: str) -> bool:
    counted = _COUNTED.fullmatch(before)
    return bool(counted) and sku == counted[1] + str(int(counted[2]) + 1).zfill(len(counted[2]))


def sku_text(skus: Iterable[str | None]) -> str:
    """'PD25-008 to 010', or 'A1, B7 and 3 more'."""
    runs = []
    for sku in sorted(filter(None, skus), key=sku_order):
        if runs and _follows(sku, runs[-1][-1]):
            runs[-1].append(sku)
        else:
            runs.append([sku])
    return _first_few(runs, lambda run: run[0] if len(run) == 1 else f"{run[0]} to {_COUNTED.fullmatch(run[-1])[2]}")


def serial_text(serials: Iterable[int | None], print_run: int | None) -> str:
    """'7/50, 23/50', or only the number when the catalog has no print run."""
    of = f"/{print_run}" if print_run else ""
    return _first_few([[serial] for serial in sorted(filter(None, serials))], lambda run: f"{run[0]}{of}")


def _first_few(runs: list[list], write: Callable[[list], str], most: int = 2) -> str:
    more = sum(map(len, runs[most:]))
    return ", ".join(map(write, runs[:most])) + (f" and {more} more" if more else "")
