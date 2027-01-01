"""What the download of someone's data is made of: the names of its files, and how it is split."""

from collections.abc import Iterable, Sequence

PART_BYTES = 200_000_000  # of photos in one ZIP, because the browser of a phone keeps all of it in memory
MOST_LINKS = 50  # that one call gives. Each batch has to arrive before its links stop working.
# How long someone has to confirm their address. The email, the page and the privacy policy say so too.
UNCONFIRMED_DAYS = 7

CARDS = "cards.csv"
SALES = "saved-sales.csv"
VALUES = "daily-values.csv"
INVENTORIES = "inventories.csv"
DATES = "dates-added.csv"
ACCOUNT = "account.json"
READ_ME = "read-me.txt"
PHOTOS = "photos"  # a folder
_CLOSE_UP = "close-up"


def cards_names(files: int) -> list[str]:
    """cards.csv, or cards-1.csv and so on when there are several."""
    if files == 1:
        return [CARDS]
    return [f"{CARDS.removesuffix('.csv')}-{n}.csv" for n in range(1, files + 1)]


def photo_name(card: object, side: str | None, number: int) -> str:
    """The file of one photo. `card` is the card's ID in the CSV file, and a close-up has no side but a number."""
    return f"{PHOTOS}/{card}-{side or f'{_CLOSE_UP}-{number}'}.jpg"


def split_photos(sizes: Iterable[int]) -> list[int]:
    """How many photos go in each part, in order. There is always a first part, because it has the other files."""
    parts, filled = [0], 0
    for size in sizes:
        if parts[-1] and filled + size > PART_BYTES:
            parts.append(0)
            filled = 0
        parts[-1] += 1
        filled += size
    return parts


def read_me(cards: Sequence[str]) -> str:
    many = len(cards) > 1
    names = f"{cards[0]} to {cards[-1]}" if many else cards[0]
    how = " one after the other" if many else ""
    lines = (
        "Everything that Soft Corners has about you and your cards.",
        "",
        names,
        "  Every card in all of your inventories, sold ones too.",
        f"  To add them to an account, pick “Import or export” on the inventory page and import{how or ' it'}.",
        "  Cards that are already there are not added again.",
        SALES,
        "  The sales that you saved to work out what your cards are worth.",
        VALUES,
        "  What each inventory was worth, night by night.",
        INVENTORIES,
        "  Your inventories, also the empty ones.",
        DATES,
        f"  When you added each card and purchase. The IDs are the ones in {names}.",
        ACCOUNT,
        "  Your username, email and settings. Your password isn’t in it, and we can’t read it either.",
        PHOTOS,
        "  Your photos. Each name starts with the ID of its card. If your download has several parts, each part",
        "  has some of the photos, and only the first part has the other files.",
        "",
        "Only the cards can be imported again. Times are in UTC.",
    )
    return "\r\n".join(lines) + "\r\n"
