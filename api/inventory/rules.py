"""Which columns the inventory has, and how the details of a card are read and written out."""

import re
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from enum import StrEnum

MOST_COPIES = 100  # that can be added at once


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
    "place": "Kept in",
    "serial": "Serial",
    "team": "Team",
}
# What each kind of screen shows until the user chooses. A phone has the number under the name, and the copies
# beside it.
FIRST_COLUMNS = {
    Screen.DESKTOP: ("number", "parallel", "sku", "condition", "copies", "place"),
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


# --- grades ----------------------------------------------------------------------------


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
