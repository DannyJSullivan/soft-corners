"""The shape of people and rosters from outside. Integrations return these."""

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
