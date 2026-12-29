"""The shape of game stats from outside, and what the stats need from the place that keeps raw files."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from stats.models import StatRole

# What each count is called, whatever a source calls it.
BATTING = ("AB", "R", "H", "2B", "3B", "HR", "RBI", "BB", "SO", "SB", "CS", "HBP", "SF", "SH", "DP")
# GS = games started, OUTS = innings as outs, BF = batters faced, PIT = pitches, AB = at-bats against,
# GO and FO = outs on the ground and in the air, INHR and INHRS = inherited runners, and how many scored.
PITCHING = (
    "GS", "OUTS", "H", "R", "ER", "BB", "SO", "HR", "BF", "PIT", "W", "L", "SV", "AB", "GO", "FO", "INHR", "INHRS"
)  # fmt: skip


@dataclass(frozen=True)
class GameLine:
    """One player's batting or pitching in one game."""

    player_id: str  # the source's own ID
    player_name: str  # only to name them in a report, never to find them
    team_id: str  # the source's own ID
    role: StatRole
    counts: Mapping[str, int]
    perf_score: Decimal | None = None


@dataclass(frozen=True)
class Game:
    id: str
    played_on: date
    level: str  # "" = unknown, so the game has to wait
    postseason: bool
    lines: tuple[GameLine, ...]


class SavedFile(Protocol):
    @property
    def body(self) -> bytes: ...


class RawStore(Protocol):
    """Each call raises shared.errors.Unavailable when the store doesn't answer."""

    def read(self, name: str) -> SavedFile | None: ...

    def save_file(self, name: str, body: bytes) -> None: ...

    def size(self) -> int: ...
