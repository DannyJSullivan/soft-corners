"""The CSV file of someone's cards: its columns, how each cell is written, and how it is read back. Also the columns
of the other CSV files in the download of someone's data, which are never read back.

People open the file in a spreadsheet, which changes what it takes for a number or a day: 0012345678 becomes
12345678, and 3-2 becomes March 2. Cells that it would change are written as ="0012345678", which spreadsheets
show as it is. A file that a spreadsheet saved again no longer has that, so reading works with or without it.
"""

import csv
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO
from uuid import UUID, uuid5

from pydantic import TypeAdapter, ValidationError

from catalog.rules import BASE
from inventory.rules import (
    CONDITION_HINTS,
    FUTURE_DAY,
    GRADED_AND_RAW,
    NAME_LENGTH,
    NOT_GRADED,
    NOTES_LENGTH,
    TEXT_LENGTH,
    many_lines,
    one_line,
    shares,
)
from shared.dates import is_future
from shared.errors import Refused
from shared.numbers import MAX_INTEGER, Money

MOST_BYTES = 4_000_000  # Vercel's functions take 4.5 MB, and it names no limit for what it passes on
MOST_ROWS = 20_000
SLAB_DIGITS = {"BGS": 10, "BVG": 10}  # how long a company's slab numbers are, where they start with zeros


class Unreadable(ValueError):
    """What is wrong with a cell."""


# --- kinds of cells --------------------------------------------------------------------

_FORMULA_LENGTH = 255  # the longest text that Excel takes in a formula
_IN_QUOTES = re.compile(r'"((?:[^"]|"")*)"')
_KEPT = re.compile(r'="(?:[^"]|"")*"(?:&"(?:[^"]|"")*")*')
_PLAIN_NUMBER = re.compile(r"[1-9][0-9]{0,14}(?:\.[0-9]*[1-9])?")  # this one stays as it is
_WORD = re.compile(r"[^\W\d_]+")
_IN_NUMBERS_AND_DAYS = re.compile(
    r"jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sept?(ember)?|oct(ober)?|nov(ember)?"
    r"|dec(ember)?|e|am?|pm?",
    re.IGNORECASE,
)
_ROUNDED = re.compile(r"\d(?:\.\d+)?E\+?\d+", re.IGNORECASE)
_AMOUNT = re.compile(r"\$?\s*((?:\d+|\d{1,3}(?:,\d{3})+)?(?:\.\d+)?)")
_MONEY = TypeAdapter(Money)


def _keep(text: str) -> str:
    """The text as a formula, so that a spreadsheet doesn't change it."""
    parts = [text[start : start + _FORMULA_LENGTH] for start in range(0, len(text), _FORMULA_LENGTH)]
    return "=" + "&".join('"' + part.replace('"', '""') + '"' for part in parts)


def _kept(cell: str) -> str:
    """The text of a cell, whether or not it is a formula from _keep."""
    cell = cell.strip()
    if not _KEPT.fullmatch(cell):
        return cell
    return "".join(part.replace('""', '"') for part in _IN_QUOTES.findall(cell))


def _would_change(text: str) -> bool:
    """Whether a spreadsheet could take the text for a formula, a number, a day or a time."""
    if text.startswith(("=", "+", "-", "@")):
        return True
    if _PLAIN_NUMBER.fullmatch(text) or not re.search(r"\d", text):
        return False
    return all(_IN_NUMBERS_AND_DAYS.fullmatch(word) for word in _WORD.findall(text))


def _write_text(text: str) -> str:
    return _keep(text) if _would_change(text) else text


def _read_text(longest: int, tidy: Callable[[str], str] = one_line) -> Callable[[str], str]:
    def read(cell: str) -> str:
        text = tidy(cell)
        if len(text) > longest:
            raise Unreadable(f"It has {len(text)} characters, and {longest} is the most.")
        return text

    return read


def _read_exact(cell: str) -> str:
    text = _read_text(TEXT_LENGTH)(cell)
    if _ROUNDED.fullmatch(text):
        raise Unreadable(f"A spreadsheet rounded this number to {text}. Type it again in a cell with the format Text.")
    return text


def _read_whole(cell: str) -> int:
    if not re.fullmatch(r"[0-9]{1,10}", cell) or not 1 <= int(cell) <= MAX_INTEGER:
        raise Unreadable(f"“{cell}” isn’t a whole number.")
    return int(cell)


def _read_money(cell: str) -> Decimal:
    amount = _AMOUNT.fullmatch(cell)
    try:
        return _MONEY.validate_python(amount[1].replace(",", "") if amount else cell)
    except ValidationError as error:
        raise Unreadable(f"“{cell}” isn’t an amount like 12.50.") from error


_MONTH_FIRST = re.compile(r"\d{1,2}/\d{1,2}/(?:\d{4}|\d{2})")


def _read_day(cell: str) -> date:
    """2026-06-14, or how an American spreadsheet writes it: 6/14/2026 or 6/14/26."""
    way = "%Y-%m-%d"
    if _MONTH_FIRST.fullmatch(cell):
        way = "%m/%d/%Y" if len(cell.rpartition("/")[2]) == 4 else "%m/%d/%y"
    try:
        return datetime.strptime(cell, way).date()
    except ValueError as error:
        raise Unreadable(f"“{cell}” isn’t a day like 2026-06-14.") from error


def _read_id(cell: str) -> UUID:
    try:
        return UUID(cell)
    except ValueError as error:
        raise Unreadable("Only an exported file has these. Leave it empty for something new.") from error


def _read_yes(cell: str) -> bool:
    answers = {"yes": True, "true": True, "no": False, "false": False}
    if cell.lower() not in answers:
        raise Unreadable(f"“{cell}” isn’t Yes or No.")
    return answers[cell.lower()]


def _write_condition(condition: str) -> str:
    return condition.replace("_", " ").capitalize()


def _read_condition(cell: str) -> str:
    condition = one_line(cell).lower().replace(" ", "_")
    if condition not in CONDITION_HINTS:
        raise Unreadable(f"“{cell}” isn’t one of {', '.join(map(_write_condition, CONDITION_HINTS))}.")
    return condition


@dataclass(frozen=True)
class _Kind:
    write: Callable[..., str]
    read: Callable[[str], object]


_TEXT = _Kind(_write_text, _read_text(TEXT_LENGTH))
_EXACT = _Kind(_keep, _read_exact)  # always kept, because every digit counts
_WHOLE = _Kind(str, _read_whole)
_AMOUNT_PAID = _Kind(lambda amount: f"{amount:.2f}", _read_money)
_DAY = _Kind(date.isoformat, _read_day)
_ID = _Kind(str, _read_id)
# These two are never read back.
_COUNT = _Kind(str, str)
_MOMENT = _Kind(lambda moment: f"{moment.astimezone(UTC):%Y-%m-%d %H:%M:%S}", str)

# --- columns ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Column:
    title: str
    kind: _Kind = _TEXT
    needed: bool = False


# In the order of the file. The keys are the fields of InventoryItem where there is one.
FILE_COLUMNS = {
    "permanent_id": _Column("Card ID", _ID),
    "inventory": _Column("Inventory", _Kind(_write_text, _read_text(NAME_LENGTH)), needed=True),
    "release": _Column("Release", needed=True),
    "set": _Column("Set", needed=True),
    "number": _Column("Card number", _EXACT, needed=True),
    "variation": _Column("Variation"),
    "parallel": _Column("Parallel"),
    "player": _Column("Player", _Kind(_write_text, str)),  # only for people: the import doesn't look at it
    "serial_number": _Column("Serial number", _WHOLE),
    "sku": _Column("SKU", _EXACT),
    "condition": _Column("Condition", _Kind(_write_condition, _read_condition)),
    "grader": _Column("Grading company"),
    "grade": _Column("Grade"),
    "cert_number": _Column("Slab number", _EXACT),
    "grading_cost": _Column("Grading cost", _AMOUNT_PAID),
    "value_override": _Column("Your estimate", _AMOUNT_PAID),
    "value_override_on": _Column("Estimated on", _DAY),
    "purchase_id": _Column("Purchase ID", _ID),
    "purchased_on": _Column("Bought on", _DAY),
    "source": _Column("Seller"),
    "total_cost": _Column("Purchase total", _AMOUNT_PAID),
    "purchase_price": _Column("Share of purchase", _AMOUNT_PAID),
    "purchase_price_typed": _Column("Share typed", _Kind(lambda typed: "Yes" if typed else "", _read_yes)),
    "sold_on": _Column("Sold on", _DAY),
    "sold_price": _Column("Sold for", _AMOUNT_PAID),
    "selling_costs": _Column("Selling costs", _AMOUNT_PAID),
    "storage_location": _Column("Kept in"),
    "notes": _Column("Notes", _Kind(_write_text, _read_text(NOTES_LENGTH, many_lines))),
}
PURCHASE = ("purchased_on", "source", "total_cost")


_NAMES = ("release", "set", "number", "variation", "parallel", "player")
SALE_COLUMNS = {
    **{key: FILE_COLUMNS[key] for key in (*_NAMES, "grader", "grade")},
    "price": _Column("Sold for", _AMOUNT_PAID),
    "currency": _Column("Currency"),
    "as_of": _Column("Sold on", _DAY),
    "source_url": _Column("Link"),
}
INVENTORY_COLUMNS = {
    "name": FILE_COLUMNS["inventory"],
    "cards": _Column("Cards", _COUNT),
    "created_at": _Column("Added (UTC)", _MOMENT),
}
VALUE_COLUMNS = {
    "inventory__name": FILE_COLUMNS["inventory"],
    "as_of": _Column("Day", _DAY),
    "market_value": _Column("Value", _AMOUNT_PAID),
    "cost_basis": _Column("Cost", _AMOUNT_PAID),
    "priced_items": _Column("Cards with a price", _COUNT),
    "unpriced_items": _Column("Cards without a price", _COUNT),
}
ADDED_COLUMNS = {
    "what": _Column("Card or purchase"),
    "permanent_id": _Column("ID", _ID),
    "created_at": _Column("Added (UTC)", _MOMENT),
}

_Columns = Mapping[str, _Column]


def _cells(row: Mapping[str, object], columns: _Columns = FILE_COLUMNS) -> list[str]:
    return ["" if row.get(key) is None else column.kind.write(row[key]) for key, column in columns.items()]


def _lines(rows: Iterable[Sequence[str]]) -> str:
    file = StringIO(newline="")
    csv.writer(file).writerows(rows)
    return file.getvalue()


def _first_line(columns: _Columns) -> str:
    # Without the mark in front, Excel doesn't read accents.
    return "\ufeff" + _lines([[column.title for column in columns.values()]])


def write_file(rows: Iterable[Mapping[str, object]], columns: _Columns = FILE_COLUMNS) -> str:
    return _first_line(columns) + _lines(_cells(row, columns) for row in rows)


def write_files(cards: Sequence[Mapping[str, object]]) -> list[str]:
    """The same file, or several when one would be too large to import. Cards that were bought together stay in one
    file, because an even share only looks even beside the others."""
    whole = write_file(cards)
    if _fits(len(cards), len(whole.encode())):
        return [whole]
    lots: dict[object, list[str]] = defaultdict(list)
    for number, card in enumerate(cards):
        lots[card["purchase_id"] or number].append(_lines([_cells(card)]))
    first = _first_line(FILE_COLUMNS)
    start = len(first.encode())
    chunks: list[tuple[list[str], int]] = []  # what has to stay together, and its bytes
    for lot in lots.values():
        size = sum(len(line.encode()) for line in lot)
        # A lot that is larger than a whole file has to be split.
        chunks += [(lot, size)] if _fits(len(lot), start + size) else [([line], len(line.encode())) for line in lot]
    files: list[list[str]] = [[]]
    filled = start
    for chunk, size in chunks:
        if not _fits(len(files[-1]) + len(chunk), filled + size):
            files.append([])
            filled = start
        files[-1] += chunk
        filled += size
    return [first + "".join(lines) for lines in files]


def _fits(rows: int, size: int) -> bool:
    return rows <= MOST_ROWS and size <= MOST_BYTES


# --- reading ---------------------------------------------------------------------------


@dataclass
class FileRow:
    number: int  # as a spreadsheet counts them
    card: dict[str, object]  # by the keys of FILE_COLUMNS. An empty cell is None
    problems: list[str] = field(default_factory=list)  # why it can't be imported
    warnings: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        """'1 Gold Foil, Ada Example', to find the row by."""
        version = [self.card[key] for key in ("number", "parallel") if self.card[key]]
        return ", ".join(filter(None, (" ".join(version), self.card["player"])))


@dataclass(frozen=True)
class CardsFile:
    rows: list[FileRow]
    notes: list[str]  # about the whole file


def read_file(body: bytes, now: datetime) -> CardsFile:
    """Every row with a card. Each has a permanent ID, unless its own can't be read."""
    known, ignored, records = _records(body)
    rows, month_first = [], False
    for number, record in records:
        cells = {key: _kept(record[place]) if place < len(record) else "" for key, place in known.items()}
        row = FileRow(number, dict.fromkeys(FILE_COLUMNS))
        for key, column in FILE_COLUMNS.items():
            if not (cell := cells.get(key)):
                if column.needed:
                    row.problems.append(f"{column.title} is empty.")
                continue
            try:
                value = column.kind.read(cell)
                row.card[key] = None if value == "" else value
            except Unreadable as error:
                row.problems.append(f"{column.title}: {error}")
            month_first |= column.kind is _DAY and bool(_MONTH_FIRST.fullmatch(cell))
        row.card["parallel"] = row.card["parallel"] or BASE
        _check(row, now)
        rows.append(row)
    if not rows:
        raise Refused("This file has no cards.")
    _settle_purchases(rows)
    _give_ids(rows)
    notes = []
    if ignored:
        notes.append(f"These columns aren’t read: {', '.join(ignored)}.")
    if month_first:
        notes.append("Days such as 6/14/2026 are read as month, day and year.")
    return CardsFile(rows, notes)


def _records(body: bytes) -> tuple[dict[str, int], list[str], list[tuple[int, list[str]]]]:
    """Where each column is, the titles that aren't ours, and the rows that aren't empty with their numbers."""
    if len(body) > MOST_BYTES:
        raise Refused(f"This file is larger than {MOST_BYTES // 1_000_000} MB. Split it into smaller ones.")
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise Refused("This isn’t a CSV file in UTF-8. In Excel, save it as “CSV UTF-8”.") from error
    first = text.partition("\n")[0]
    separator = max(",;\t", key=first.count)  # Excel uses the second one in much of Europe
    try:
        records = list(csv.reader(StringIO(text, newline=""), delimiter=separator))
    except csv.Error as error:
        raise Refused("This isn’t a CSV file.") from error
    by_title = {column.title.lower(): key for key, column in FILE_COLUMNS.items()}
    titles = [one_line(title) for title in records[0]] if records else []
    known, ignored = {}, []
    for place, title in enumerate(titles):
        key = by_title.get(title.lower())
        if key in known:
            raise Refused(f"This file has two columns called {title}.")
        if key:
            known[key] = place
        elif title:
            ignored.append(title)
    if missing := [column.title for key, column in FILE_COLUMNS.items() if column.needed and key not in known]:
        raise Refused(f"The first row must name the columns, and it has no {' or '.join(missing)}.")
    rows = [(n, record) for n, record in enumerate(records[1:], 2) if any(cell.strip() for cell in record)]
    if len(rows) > MOST_ROWS:
        raise Refused(f"This file has {len(rows):,} cards. Split it into files of at most {MOST_ROWS:,}.")
    return known, ignored, rows


def _check(row: FileRow, now: datetime) -> None:
    """What the cells of one row say together."""
    card, problems = row.card, row.problems
    if card["condition"] and (card["grader"] or card["grade"]):
        problems.append(GRADED_AND_RAW)
    elif card["cert_number"] and not card["grade"]:
        problems.append(NOT_GRADED)
    for key in ("value_override_on", "purchased_on", "sold_on"):
        if card[key] and is_future(card[key], now):
            problems.append(f"{FILE_COLUMNS[key].title}: {FUTURE_DAY}")
    sale = [card[key] is not None for key in ("sold_on", "sold_price")]
    if any(sale) != all(sale) or (card["selling_costs"] is not None and not any(sale)):
        problems.append("A sold card needs both the day and the price.")


def slab_warning(grader: str, cert: str) -> str | None:
    """What to say about a slab number that a spreadsheet may have shortened. `grader` is the company's code."""
    digits = SLAB_DIGITS.get(grader)
    if not digits or len(cert) >= digits:
        return None
    return (
        f"{grader} slab numbers have {digits} digits, and {cert} has {len(cert)}. A spreadsheet may have removed the "
        "zeros in front."
    )


def _settle_purchases(rows: Sequence[FileRow]) -> None:
    """Works out which shares were typed: the ones that say so, and the ones that aren't an even split."""
    purchases: dict[object, list[FileRow]] = {}
    for row in rows:
        purchases.setdefault(row.card["purchase_id"] or row.number, []).append(row)
    for together in purchases.values():
        first = together[0]
        bought = [first.card[key] for key in PURCHASE]
        for row in together[1:]:
            if [row.card[key] for key in PURCHASE] != bought:
                row.problems.append(
                    f"Its purchase has the same ID as the one in row {first.number}, but not the same day, seller and "
                    "total."
                )
        if first.card["total_cost"] is None and not first.card["purchase_id"]:
            first.card["total_cost"] = first.card["purchase_price"]  # a card that was bought alone
        given = [(row.card["purchase_price"], bool(row.card["purchase_price_typed"])) for row in together]
        even = shares(first.card["total_cost"], [share if typed else None for share, typed in given])
        for row, (share, typed), split in zip(together, given, even, strict=True):
            # Sorting the file can move the cents that were left over to another card.
            row.card["purchase_price_typed"] = share is not None and (
                typed or split is None or abs(share - split) > Decimal("0.01")
            )


_CARDS = UUID("5b0c1b52-6c0f-4a53-9d0e-0f6f1f0f7a11")  # never change it, or files import twice


def _give_ids(rows: Iterable[FileRow]) -> None:
    """Rows that people wrote have no card ID. Theirs comes from what they say, so that the same file adds nothing
    the second time. Rows that say the same are copies, and count up."""
    seen: Counter[str] = Counter()
    for row in rows:
        if row.card["permanent_id"] or row.problems:
            continue
        said = zip(FILE_COLUMNS, _cells(row.card), strict=True)
        text = "\n".join(f"{key}: {cell}" for key, cell in sorted(said) if cell)
        seen[text] += 1
        row.card["permanent_id"] = uuid5(_CARDS, f"{seen[text]}\n{text}")
