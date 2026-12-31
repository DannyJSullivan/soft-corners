"""When a printed name is a player we know.

Names and teams arrive through the database's norm(), which drops accents and capitals. What is left
to ignore here is spaces and punctuation, so "J.T. Example" is "JT Example".
"""

import difflib
import re
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from enum import StrEnum

SUFFIX = re.compile(r"[\s,]+(?:jr|sr|ii|iii|iv|v)\.?$")
SIMILAR = 0.8


class Evidence(StrEnum):
    """What ties a person to a printed name, best first. Only TEAM is enough to link them."""

    TEAM = "team"
    OTHER_TEAM = "other_team"
    NO_ROSTER = "no_roster"
    SUFFIX = "suffix"
    SIMILAR = "similar"


@dataclass(frozen=True)
class Candidate:
    person_id: int
    evidence: Evidence
    on_team: bool


@dataclass(frozen=True)
class Confirmed:
    """What an admin decided for the same name and team on an earlier sheet."""

    person_id: int
    offered: frozenset[int]  # everyone they could choose from


@dataclass(frozen=True)
class KnownTeam:
    id: int
    name: str
    first_year: int
    last_year: int | None  # None = current


def roster_seasons(year: int) -> tuple[int, int]:
    """The seasons that prove a team for a release. Cards often show last year's team."""
    return year - 1, year


def squash(text: str) -> str:
    return re.sub(r"[\W_]", "", text)


def name_pattern(word: str) -> str:
    """Finds a name with a word that starts like this one, for Postgres to compare with norm().

    "oneil" also finds O'Neil, "kebryan" Ke'Bryan and "jd" J. D. The word may hold only letters and digits. Each
    place for a sign is written out, because the index can't help with a sign that may be anywhere.
    """
    signs = [f"{word[:n]}[^a-z0-9 ]{word[n:]}" for n in range(1, len(word))]
    initials = [f"{word[0]}[^a-z0-9]{{1,2}}{word[1]}([^a-z0-9]|$)"] if len(word) == 2 else []
    return rf"\m({'|'.join([word, *signs, *initials])})"


def _similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def _without_suffix(name: str) -> str:
    return squash(SUFFIX.sub("", name))


class People:
    """Everyone a printed name could mean."""

    def __init__(self, names: Iterable[tuple[int, str]], rosters: Iterable[tuple[str, int]]):
        """`names` has every spelling of each person. `rosters` has who was on each team, in the
        seasons that count."""
        self._by_name, self._by_base, self._names = defaultdict(set), defaultdict(set), defaultdict(set)
        for person, name in names:
            self._by_name[squash(name)].add(person)
            self._by_base[_without_suffix(name)].add(person)
            self._names[person].add(squash(name))
        self._on_team = defaultdict(set)
        for team, person in rosters:
            self._on_team[squash(team)].add(person)

    def candidates(self, name: str, team: str) -> list[Candidate]:
        """Everyone with this name, best first, or the team's closest names when nobody has it."""
        printed = squash(name)
        if not printed:
            return []
        on_team = self._on_team.get(squash(team), set())
        same = self._by_name.get(printed, set())

        found = [Candidate(p, self._evidence(p, on_team), p in on_team) for p in same]
        found += [
            Candidate(p, Evidence.SUFFIX, p in on_team)
            for p in self._by_base.get(_without_suffix(name), set()) - same
        ]
        if not found:
            found = [Candidate(p, Evidence.SIMILAR, True) for p in on_team if self._is_similar(p, printed)]
        order = list(Evidence)
        return sorted(found, key=lambda c: (order.index(c.evidence), not c.on_team, c.person_id))

    @staticmethod
    def _evidence(person: int, on_team: Collection[int]) -> Evidence:
        if not on_team:
            return Evidence.NO_ROSTER
        return Evidence.TEAM if person in on_team else Evidence.OTHER_TEAM

    def _is_similar(self, person: int, printed: str) -> bool:
        return any(_similarity(name, printed) >= SIMILAR for name in self._names[person])


def pick(candidates: Collection[Candidate], confirmed: Confirmed | None = None) -> int | None:
    """The person this name must be, or None when an admin has to decide."""
    on_team = [c for c in candidates if c.on_team]
    if confirmed:
        # The same question gets the same answer, unless the rosters show someone who wasn't a choice.
        if {c.person_id for c in on_team} <= confirmed.offered | {confirmed.person_id}:
            return confirmed.person_id
        return None
    # A teammate whose name differs only by a suffix could be the one on the card.
    if len(on_team) == 1 and on_team[0].evidence == Evidence.TEAM:
        return on_team[0].person_id
    return None


def is_likely(year: int, seasons: Collection[int], last_year: int | None) -> bool:
    """Whether a release from this year would show someone, given the seasons they were on a roster: they
    were playing around then, or had retired before."""
    recent = roster_seasons(year)
    return any(season in recent for season in seasons) or (last_year is not None and last_year < min(recent))


def suggest(candidates: Collection[Candidate], team: str, likely: Collection[int]) -> int | None:
    """Who to offer an admin for a name that pick() left open: the only person with exactly this name, if
    is_likely() says so. It is never enough to link them. Without a printed team nobody is suggested,
    because a celebrity can share a name with a player."""
    if not team or len(candidates) != 1:
        return None
    (only,) = candidates
    exact = only.evidence in (Evidence.OTHER_TEAM, Evidence.NO_ROSTER)
    return only.person_id if exact and only.person_id in likely else None


def team_candidates(printed: str, teams: Iterable[KnownTeam]) -> list[int]:
    """The teams with this name, or the closest names when there are none. Best first."""
    name = squash(printed)
    if not name:
        return []
    known = [(squash(team.name), team.id) for team in teams]
    if same := [pk for other, pk in known if other == name]:
        return same
    # "Scranton/Wilkes-Barre" is short for a longer name.
    close = [(1.0 if other.startswith(name) else _similarity(other, name), pk) for other, pk in known]
    return [pk for score, pk in sorted(close, key=lambda c: (-c[0], c[1])) if score >= SIMILAR]


def pick_team(printed: str, teams: Iterable[KnownTeam], year: int) -> int | None:
    """The only team with this name in the seasons that count for a release, or None."""
    first, last = roster_seasons(year)
    same = [
        team.id
        for team in teams
        if squash(team.name) == squash(printed)
        and team.first_year <= last
        and (team.last_year is None or team.last_year >= first)
    ]
    return same[0] if len(same) == 1 else None
