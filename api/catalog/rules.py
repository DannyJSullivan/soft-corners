"""How the catalog names and orders things."""

import re
import unicodedata

BASE = "Base"  # the regular version of every card, which is a parallel too
# What a card can say about being a player's first of some kind, besides RC. "1st" is Bowman's.
MARKS = ("1st", "Pro Debut")
MAX_INTEGER = 2**31 - 1


def slug(name: str) -> str:
    """'2025 Topps Pro Debut Baseball' -> '2025-topps-pro-debut-baseball', without accents."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "-", re.sub(r"['\u2019]", "", plain).casefold()).strip("-")


def number_sort(number: str) -> int | None:
    """The number a card is listed by: 'PD-12' -> 12, '7b' -> 7, 'CPA-SO' -> None."""
    digits = re.search(r"(\d+)[A-Za-z]?$", number)
    return int(digits[1]) if digits and int(digits[1]) <= MAX_INTEGER else None
