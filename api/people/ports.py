"""The shape of people, rosters, clubs and team names from outside. Integrations return all but ClubName."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

# How person_external_id and franchise_external_id write that an ID is Retrosheet's.
RETROSHEET_ID = "retro"


@dataclass(frozen=True)
class RegisterPerson:
    """One person in a register of baseball people. They have an MLB ID, a Retrosheet ID or both."""

    mlb_id: str | None
    name: str
    birth_date: date | None = None
    first_year: int | None = None
    last_year: int | None = None
    retrosheet_id: str | None = None


@dataclass(frozen=True)
class RosterPlayer:
    source_id: str
    mlb_id: str | None
    name: str
    birth_date: date | None = None


@dataclass(frozen=True)
class Roster:
    """Everyone who played for one team in one season."""

    team_id: str  # the source's own ID, never its abbreviation
    team_name: str  # in that season
    franchise_name: str  # today
    season: int
    players: tuple[RosterPlayer, ...]


@dataclass(frozen=True)
class ClubName:
    """Another name of a club we have, and the years it was used."""

    team_id: int  # the club under any of its names
    first_year: int
    last_year: int | None = None  # None = still in use


@dataclass(frozen=True)
class NamedYears:
    """What a club was called in these years."""

    name: str
    first_year: int
    last_year: int | None = None  # None = still in use


@dataclass(frozen=True)
class Club:
    """A club through its whole history."""

    ids: Mapping[str, tuple[str, ...]]  # its IDs at each source, which can have one for each city
    names: tuple[NamedYears, ...]  # oldest first, and a name can come back
