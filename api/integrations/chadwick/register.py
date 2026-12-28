"""The Chadwick Bureau's register of baseball people. ODC-BY license: the site must credit it."""

import csv
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from datetime import date
from io import TextIOWrapper
from urllib.request import urlopen

from people.ports import RegisterPerson

ADDRESS = "https://raw.githubusercontent.com/chadwickbureau/register/master/data/people-{}.csv"
FILES = "0123456789abcdef"

# The register has over 500,000 people. Keep those who can be on a card and matched to a roster:
# anyone who reached MLB, and minor leaguers since a few years before NatStat's records start.
MINORS_SINCE = 2005


def _open(url: str) -> Iterable[str]:
    return TextIOWrapper(urlopen(url, timeout=60), encoding="utf-8", newline="")


def people(open_file: Callable[[str], Iterable[str]] = _open) -> Iterator[RegisterPerson]:
    for name in FILES:
        with closing(open_file(ADDRESS.format(name))) as lines:
            for row in csv.DictReader(lines):
                if row["key_mlbam"] and _wanted(row):
                    yield _person(row)


def _wanted(row: dict) -> bool:
    return bool(row["mlb_played_first"]) or int(row["pro_played_last"] or 0) >= MINORS_SINCE


def _person(row: dict) -> RegisterPerson:
    born = [row["birth_year"], row["birth_month"], row["birth_day"]]
    return RegisterPerson(
        mlb_id=row["key_mlbam"],
        name=" ".join(filter(None, (row["name_first"], row["name_last"], row["name_suffix"]))),
        birth_date=date(*map(int, born)) if all(born) else None,
        first_year=_year(row["pro_played_first"] or row["mlb_played_first"]),
        last_year=_year(row["pro_played_last"] or row["mlb_played_last"]),
        retrosheet_id=row["key_retro"] or None,
    )


def _year(text: str) -> int | None:
    return int(text) if text else None
