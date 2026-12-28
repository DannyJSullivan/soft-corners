"""The shape of a release from outside the catalog. The set import builds one."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class NewPerson:
    person_id: int
    printed_name: str
    team_id: int


@dataclass(frozen=True)
class NewCard:
    number: str
    is_rookie: bool
    marks: tuple[str, ...]
    people: tuple[NewPerson, ...]  # in the order printed. Someone shown with two teams is here twice.


@dataclass(frozen=True)
class NewParallel:
    name: str
    print_run: int | None
    numbers: frozenset[str]  # the cards it was made for


@dataclass(frozen=True)
class NewSet:
    name: str
    kind: str
    print_run: int | None  # of the regular cards
    parallels: tuple[NewParallel, ...]  # without the regular version, which every set gets
    cards: tuple[NewCard, ...]


@dataclass(frozen=True)
class NewRelease:
    category_id: int
    maker: str
    brand: str
    name: str
    year: int
    season_label: str
    released_on: date | None
    sets: tuple[NewSet, ...]
