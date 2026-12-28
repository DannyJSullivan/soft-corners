"""The shape of a release from outside the catalog. The set import builds one."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class NewPerson:
    person_id: int
    printed_name: str
    team_id: int | None  # None = the card shows no team


@dataclass(frozen=True)
class NewCard:
    number: str
    is_rookie: bool
    marks: tuple[str, ...]
    people: tuple[NewPerson, ...]  # in the order printed. Someone shown with two teams is here twice.
    title: str = ""  # such as "League Leaders"
    team_id: int | None = None  # only for a card that shows no player, such as a team card

    def shows_the_same_as(self, other: "NewCard") -> bool:
        """Whether both show the same people, or the same team when they show nobody."""
        people, others = ({person.person_id for person in card.people} for card in (self, other))
        return people == others and (bool(people) or self.team_id == other.team_id)


@dataclass(frozen=True)
class NewParallel:
    name: str
    print_run: int | None
    numbers: frozenset[str]  # the cards it was made for
    found_in: tuple[str, ...] = ()  # the other products whose boxes have it


@dataclass(frozen=True)
class NewSet:
    name: str
    kind: str
    print_run: int | None  # of the regular cards
    parallels: tuple[NewParallel, ...]  # without the regular version, which every set gets
    cards: tuple[NewCard, ...]
    varies: str | None = None  # for a variation set, the name of the set it varies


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
