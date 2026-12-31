"""Plain calculations about stats."""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import floor

# In bytes. Neon refuses every write at 1 GB, also those of people's own cards, and we decide about
# paying at 800 MB. One more day of games and the season totals fit between these two.
MOST_STORED = 800_000_000
STOP_AT = 780_000_000

# The result codes of pitches that were swung at, bunts included. NatStat's own swung_at misses many.
CONTACT = frozenset("FXDEL")  # a foul, in play (an out, no out, or a run scored), and a foul bunt
MISSED = frozenset("SWTMO")  # as FanGraphs counts, a foul tip is a miss

# The strike zone on NatStat's map of pitch locations: left, right, top and bottom. NatStat's own zone is
# too big and off center. This box agrees with 92.5% of 132,266 calls on 12 days of 2026, and one box
# works for MLB and the minors.
ZONE = (85, 149, 148, 196)


def count_pitch(result: str, x: float, y: float) -> tuple[str, ...]:
    """What one pitch adds to, by the first letter Z in the zone or O outside it.

    ZP and OP are pitches, ZS and OS swings, and ZC and OC swings that touched the ball.
    """
    left, right, top, bottom = ZONE
    place = "Z" if left <= x <= right and top <= y <= bottom else "O"
    if result in CONTACT:
        return f"{place}P", f"{place}S", f"{place}C"
    return (f"{place}P", f"{place}S") if result in MISSED else (f"{place}P",)


# --- what a player page shows ----------------------------------------------------------

LEVELS = ("MLB", "AAA", "AA", "A+", "A", "ROK")  # highest first
RECENT = (7, 15, 30)  # days, counted back from a player's last game
RECENT_UNTIL = 240  # days after that game. A winter fits in it, and a lost year doesn't.

# The first season in which a sacrifice fly counts against the on-base percentage. Before it, some
# seasons had them, and they counted as sacrifice bunts do.
SF_SINCE = 1954

# All swing counts of the 2026 MLB season together, for the row that a player is compared with. That row
# is left out while this is empty.
TYPICAL_SWINGS: Mapping[str, int] = {}


class Gap(Exception):
    """Some of the games lack a count that a stat needs."""


@dataclass(frozen=True)
class Counts:
    """What someone did in some games, by the names in ports.py and count_pitch, with G for the games."""

    counts: Mapping[str, int]  # one that isn't there is zero
    partial: frozenset[str] = frozenset()  # those that some of the games lack, so they are too low

    def __getitem__(self, name: str) -> int:
        if name in self.partial:
            raise Gap(name)
        return self.counts.get(name, 0)


def season_counts(season: int, games: int, counts: Mapping[str, int], partial: frozenset[str]) -> Counts:
    """The counts of one season, ready to be added to those of others."""
    counts = {**counts, "G": games}
    if season < SF_SINCE:
        counts["SH"] = counts.get("SH", 0) + counts.pop("SF", 0)
        partial -= {"SF"}  # most of these seasons had no such count, so it isn't a gap
    return Counts(counts, partial)


def add_up(parts: Iterable[Counts]) -> Counts:
    """Several teams, seasons or games as one. Rates come from the sums, and are never averaged."""
    total, partial = Counter(), frozenset()
    for part in parts:
        total.update(part.counts)
        partial |= part.partial
    return Counts(total, partial)


@dataclass(frozen=True)
class Written:
    text: str | None  # None = it can't be worked out
    gap: bool = False  # some of the games lack a count that it needs


@dataclass(frozen=True)
class Stat:
    name: str  # the heading of its column
    meaning: str
    write: Callable[[Counts], Written]


def _decimal(value: Fraction, places: int) -> str:
    """Exact, and a half always goes up. Python's own rounding does neither."""
    whole, rest = divmod(floor(value * 10**places + Fraction(1, 2)), 10**places)
    return f"{whole}.{rest:0{places}}"


def _average(value: Fraction) -> str:
    return _decimal(value, 3).removeprefix("0")


def _two_places(value: Fraction) -> str:
    return _decimal(value, 2)


def _percent(value: Fraction) -> str:
    return f"{_decimal(value * 100, 1)}%"


def _innings(outs: int) -> str:
    return f"{outs // 3}.{outs % 3}"


def _count(name: str, meaning: str, *parts: str, form: Callable[[int], str] = str) -> Stat:
    def write(counts: Counts) -> Written:
        total = sum(counts.counts.get(part, 0) for part in parts)
        if counts.partial.isdisjoint(parts):
            return Written(form(total))
        return Written(f"{form(total)}+" if total else None, gap=True)  # at least so many

    return Stat(name, meaning, write)


def _rate(name: str, meaning: str, form: Callable[[Fraction], str], work_out: Callable[[Counts], Fraction]) -> Stat:
    def write(counts: Counts) -> Written:
        try:
            return Written(form(work_out(counts)))
        except Gap:
            return Written(None, gap=True)
        except ZeroDivisionError:
            return Written(None)

    return Stat(name, meaning, write)


PLATE_APPEARANCES = ("AB", "BB", "HBP", "SF", "SH")


def _pa(c: Counts) -> int:
    return sum(c[part] for part in PLATE_APPEARANCES)


def _extra_bases(c: Counts) -> int:
    return c["2B"] + 2 * c["3B"] + 3 * c["HR"]


def _on_base(c: Counts) -> Fraction:
    return Fraction(c["H"] + c["BB"] + c["HBP"], c["AB"] + c["BB"] + c["HBP"] + c["SF"])


def _slugging(c: Counts) -> Fraction:
    return Fraction(c["H"] + _extra_bases(c), c["AB"])


# By role, as StatRole in models.py names them.
MAIN = {
    "batting": (
        _count("G", "Games", "G"),
        _count("PA", "Plate appearances", *PLATE_APPEARANCES),
        _rate("AVG", "Hits per at-bat", _average, lambda c: Fraction(c["H"], c["AB"])),
        _rate("OBP", "On-base percentage", _average, _on_base),
        _rate("SLG", "Slugging: bases from hits per at-bat", _average, _slugging),
        # Rounded once, at the end.
        _rate("OPS", "On-base percentage plus slugging", _average, lambda c: _on_base(c) + _slugging(c)),
        _count("HR", "Home runs", "HR"),
        _count("RBI", "Runs batted in", "RBI"),
        _count("SB", "Stolen bases", "SB"),
        _rate("BB%", "Walks per plate appearance", _percent, lambda c: Fraction(c["BB"], _pa(c))),
        _rate("K%", "Strikeouts per plate appearance", _percent, lambda c: Fraction(c["SO"], _pa(c))),
    ),
    "pitching": (
        _count("G", "Games", "G"),
        _count("GS", "Games started", "GS"),
        _count("W", "Wins", "W"),
        _count("L", "Losses", "L"),
        _count("SV", "Saves", "SV"),
        _count("IP", "Innings pitched. The digit after the point is outs", "OUTS", form=_innings),
        _rate("ERA", "Earned runs per nine innings", _two_places, lambda c: Fraction(27 * c["ER"], c["OUTS"])),
        _rate("WHIP", "Walks and hits per inning", _two_places, lambda c: Fraction(3 * (c["BB"] + c["H"]), c["OUTS"])),
        _count("SO", "Strikeouts", "SO"),
        _count("BB", "Walks", "BB"),
    ),
}
ADVANCED = {
    "batting": (
        _rate("ISO", "Isolated power: slugging minus average", _average, lambda c: Fraction(_extra_bases(c), c["AB"])),
        _rate(
            "BABIP", "Average on balls in play", _average,
            lambda c: Fraction(c["H"] - c["HR"], c["AB"] - c["SO"] - c["HR"] + c["SF"]),
        ),
        _rate("BB/K", "Walks per strikeout", _two_places, lambda c: Fraction(c["BB"], c["SO"])),
        _rate("HR rate", "Home runs per plate appearance", _percent, lambda c: Fraction(c["HR"], _pa(c))),
        _rate(
            "XBH rate", "Extra-base hits per plate appearance", _percent,
            lambda c: Fraction(c["2B"] + c["3B"] + c["HR"], _pa(c)),
        ),
    ),
    "pitching": (
        _rate("K%", "Strikeouts per batter faced", _percent, lambda c: Fraction(c["SO"], c["BF"])),
        _rate("BB%", "Walks per batter faced", _percent, lambda c: Fraction(c["BB"], c["BF"])),
        _rate("K/BB", "Strikeouts per walk", _two_places, lambda c: Fraction(c["SO"], c["BB"])),
        _rate("HR/9", "Home runs per nine innings", _two_places, lambda c: Fraction(27 * c["HR"], c["OUTS"])),
    ),
}  # fmt: skip
SWINGS = (
    _rate("O-Swing", "Swings at pitches outside the zone", _percent, lambda c: Fraction(c["OS"], c["OP"])),
    _rate("Z-Swing", "Swings at pitches in the zone", _percent, lambda c: Fraction(c["ZS"], c["ZP"])),
    _rate("Swing", "Swings at all pitches", _percent, lambda c: Fraction(c["OS"] + c["ZS"], c["OP"] + c["ZP"])),
    _rate("O-Contact", "Contact on swings outside the zone", _percent, lambda c: Fraction(c["OC"], c["OS"])),
    _rate("Z-Contact", "Contact on swings in the zone", _percent, lambda c: Fraction(c["ZC"], c["ZS"])),
    _rate("Contact", "Contact on all swings", _percent, lambda c: Fraction(c["OC"] + c["ZC"], c["OS"] + c["ZS"])),
    _rate(
        "SwStr", "Swings that miss, out of all pitches", _percent,
        lambda c: Fraction(c["OS"] + c["ZS"] - c["OC"] - c["ZC"], c["OP"] + c["ZP"]),
    ),
)  # fmt: skip


def batters(role: str, counts: Counts) -> int:
    """Plate appearances or batters faced, to tell which role someone has more of. A gap doesn't matter here."""
    return sum(counts.counts.get(part, 0) for part in (PLATE_APPEARANCES if role == "batting" else ("BF",)))


def has_pitches(counts: Counts) -> bool:
    return bool(counts.counts.get("ZP") or counts.counts.get("OP"))
