"""How the catalog names and orders things, and how a search is read."""

import difflib
import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import quote

from people.rules import SIMILAR
from shared.numbers import MAX_INTEGER

BASE = "Base"  # the regular version of every card, which is a parallel too
# What a card can say about being a player's first of some kind, besides RC. "1st" is Bowman's.
MARKS = ("1st", "Pro Debut")


def slug(name: str) -> str:
    """'2025 Topps Pro Debut Baseball' -> '2025-topps-pro-debut-baseball', without accents."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "-", re.sub(r"['\u2019]", "", plain).casefold()).strip("-")


def number_sort(number: str) -> int | None:
    """The number a card is listed by: 'PD-12' -> 12, '7b' -> 7, 'CPA-SO' -> None."""
    digits = re.search(r"(\d+)[A-Za-z]?$", number)
    return int(digits[1]) if digits and int(digits[1]) <= MAX_INTEGER else None


def card_name(people: Collection[str], teams: Collection[str], title: str | None) -> str:
    """'Shohei Ohtani, Juan Soto', or the team on a card that shows nobody."""
    return ", ".join(people) or ", ".join(teams) or title or "Unnamed card"


def grade_name(grader: str, label: str) -> str:
    """'PSA 9', from the company's code and the grade's label."""
    return f"{grader} {label}"


def slab_url(cert_url: str | None, cert_page_url: str, cert: str) -> str:
    """The page of one slab, or the company's lookup page when it has no address for each slab."""
    return cert_url.replace("{cert}", quote(cert, safe="")) if cert_url else cert_page_url


# --- parallels -------------------------------------------------------------------------

# "Rose Gold" is not a gold, so the longer names come first.
COLORS = (
    "Rose Gold", "Lime Green",
    "Aqua", "Black", "Blue", "Bronze", "Fuchsia", "Gold", "Green", "Magenta", "Orange", "Pink", "Platinum",
    "Purple", "Red", "Silver", "Teal", "White", "Yellow",
)  # fmt: skip
_COLOR = re.compile(rf"\b(?:{'|'.join(COLORS)})\b", re.IGNORECASE)


def color_and_finish(parallel: str) -> tuple[str | None, str | None]:
    """'Gold Rainbow Foil' -> ('Gold', 'Rainbow Foil'). With two colors, the first one counts."""
    name = re.sub(r"\(.*?\)", "", parallel)  # "Black (Gold Ink)" is a black card
    color = _COLOR.search(name)
    finish = " ".join(re.sub(r"\s*/\s*", " ", _COLOR.sub("", name)).split())
    return color[0].title() if color else None, finish or None


class PrintRun(StrEnum):
    """The groups a search can be narrowed to."""

    ONE = "1"
    TO_25 = "2-25"
    TO_99 = "26-99"
    OVER_99 = "100-up"
    NONE = "none"


# The label of each group, and its lowest and highest print run.
PRINT_RUNS = {
    PrintRun.ONE: ("One of one", 1, 1),
    PrintRun.TO_25: ("2 to 25", 2, 25),
    PrintRun.TO_99: ("26 to 99", 26, 99),
    PrintRun.OVER_99: ("100 and up", 100, MAX_INTEGER),
    PrintRun.NONE: ("Not numbered", None, None),
}

# --- search ----------------------------------------------------------------------------

ROOKIE, AUTOGRAPH, RELIC = "Rookie", "Autograph", "Relic"
# Words that ask for a kind of card.
FLAGS = {
    **dict.fromkeys(("rookie", "rookies", "rc"), ROOKIE),
    **dict.fromkeys(("autograph", "autographs", "auto", "autos"), AUTOGRAPH),
    **dict.fromkeys(("relic", "relics"), RELIC),
    "1st": "1st",
}
MAX_TERMS = 12
_SERIAL = re.compile(r"#?\d*/(\d{1,9})$")  # /50, 1/1 or 23/50


@dataclass(frozen=True)
class Term:
    """A word, or a few that belong together. A card has it when its search text does, or when the
    color or flag fits."""

    text: str
    color: str | None = None
    flag: str | None = None


@dataclass(frozen=True)
class SearchText:
    terms: tuple[Term, ...] = ()
    print_run: int | None = None
    years: tuple[int, ...] = ()


def plain_words(text: str) -> str:
    """Words with one space between them: "J.T. O'Neill, AA-1" -> "JT ONeill AA 1". Cards and searches
    both go through here. The database's norm() then drops accents and capitals."""
    joined = re.sub(r"['\u2019.]", "", unicodedata.normalize("NFC", text))
    return re.sub(r"[\W_]+", " ", joined).strip()


def read_search(text: str) -> SearchText:
    """'2026 topps ohtani gold /50' -> the words, with gold as a color, and a print run of 50."""
    print_run, words = None, []
    for word in text.split():
        if serial := _SERIAL.match(word):
            print_run = int(serial[1])
        elif plain := plain_words(word):
            words.append(plain)

    terms = []
    while words:
        word = words.pop(0)
        pair = f"{word} {words[0]}" if words else ""
        if pair.title() in COLORS:
            terms.append(Term(pair, color=pair.title()))
            words.pop(0)
        # Apart, "series 1" would also find card number 1 of Series 2.
        elif word.casefold() == "series" and words and words[0].isdecimal():
            terms.append(Term(pair))
            words.pop(0)
        else:
            color = word.title() if word.title() in COLORS else None
            terms.append(Term(word, color, FLAGS.get(word.casefold())))
    terms = tuple(dict.fromkeys(terms))[:MAX_TERMS]
    years = tuple(int(t.text) for t in terms if re.fullmatch(r"(?:18|19|20)[0-9]{2}", t.text))
    return SearchText(terms, print_run, years)


def closest_word(word: str, words: Collection[str]) -> str | None:
    """The word that a misspelled one was meant to be."""
    return next(iter(difflib.get_close_matches(word, words, n=1, cutoff=SIMILAR)), None)
