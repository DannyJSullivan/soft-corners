"""The shape of people, rosters and team names from outside. Integrations return the first two."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class RegisterPerson:
    """One person in a register of baseball people."""

    mlb_id: str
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
