"""Season totals from Retrosheet's files of every game since 1895. The site must show its credit line.

Each game has a row per player with stattype `value`, which is Retrosheet's best estimate. Where the
official record differs, an `official` row comes right after it with what the record says. Its other
counts are blank. The official ones win.
"""

import csv
import shutil
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from functools import cache
from io import TextIOWrapper
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from integrations.retrosheet.teams import RetrosheetError, team_name
from stats.ports import SeasonLine, StatRole

ADDRESS = "https://www.retrosheet.org/downloads/{}.zip"

# Our name of each count, and Retrosheet's.
BATTING = {
    "AB": "b_ab", "R": "b_r", "H": "b_h", "2B": "b_d", "3B": "b_t", "HR": "b_hr", "RBI": "b_rbi", "BB": "b_w",
    "SO": "b_k", "SB": "b_sb", "CS": "b_cs", "HBP": "b_hbp", "SF": "b_sf", "SH": "b_sh", "DP": "b_gdp",
}  # fmt: skip
PITCHING = {
    "GS": "p_gs", "OUTS": "p_ipouts", "H": "p_h", "R": "p_r", "ER": "p_er", "BB": "p_w", "SO": "p_k",
    "HR": "p_hr", "BF": "p_bfp", "W": "wp", "L": "lp", "SV": "save",
}  # fmt: skip
# A 1 or a blank, which means no. Only the `value` row says it.
YES_OR_NO = {"GS", "W", "L", "SV"}

# `playoff` means a game that broke a tie for first place, and those count. The real playoffs have names
# of their own, such as `worldseries`.
COUNTED = ("regular", "playoff")


def download(folder: Path) -> None:
    for name in ("batting", "pitching", "allplayers"):
        with urlopen(ADDRESS.format(name), timeout=60) as answer, open(folder / f"{name}.zip", "wb") as file:
            shutil.copyfileobj(answer, file)


def seasons(folder: Path) -> Iterator[tuple[int, list[SeasonLine]]]:
    """Every season with all of its lines, oldest first. Only one season is in memory at a time."""
    batting = _seasons(folder, "batting", StatRole.BATTING, BATTING)
    pitching = _seasons(folder, "pitching", StatRole.PITCHING, PITCHING)
    for (season, hitters), (same, pitchers) in zip(batting, pitching, strict=True):
        if season != same:
            raise RetrosheetError(f"The batting file has {season} where the pitching file has {same}.")
        pitched = {(line.player_id, line.team_name) for line in pitchers}
        # Most pitchers have a batting row without anything in it.
        batted = (
            line
            for line in hitters
            if any(line.counts.values()) or (line.player_id, line.team_name) not in pitched
        )
        yield season, [*batted, *pitchers]


def names(folder: Path) -> dict[str, str]:
    """What each player is called, by Retrosheet's ID."""
    rows = _rows(folder, "allplayers")
    columns = _columns(next(rows), ("id", "first", "last"))
    return {player_id: f"{first} {last}".strip() for player_id, first, last in map(columns, rows)}


def _seasons(
    folder: Path, file: str, role: StatRole, columns: dict[str, str]
) -> Iterator[tuple[int, list[SeasonLine]]]:
    name_in = cache(team_name)
    newest = 0
    for year, rows in groupby(_games(folder, file, columns), key=itemgetter(0)):
        season = int(year)
        if season <= newest:
            raise RetrosheetError(f"The {file} file has {season} after {newest}, so it isn't in order.")
        newest, played = season, defaultdict(list)
        for _, game, player, team, counts in rows:
            if name := name_in(team, season):
                played[player, name].append((game, counts))
        yield season, [_add_up(player, name, role, columns, games) for (player, name), games in played.items()]


def _add_up(
    player: str, team: str, role: StatRole, columns: dict[str, str], games: list[tuple[str, Sequence[str]]]
) -> SeasonLine:
    # Without at-bats, a game's other counts would make every average too high. So it only counts as played.
    known = [counts for _, counts in games if role is StatRole.PITCHING or counts[0]]
    totals, partial = dict.fromkeys(columns, 0), []
    for name, column in zip(columns, zip(*known, strict=True), strict=False):
        totals[name] = sum(map(int, filter(None, column)))
        if "" in column and name not in YES_OR_NO:
            partial.append(name)
    if not known:
        partial = list(columns)
    # A player who left a game and came back has two rows in it.
    return SeasonLine(player, team, role, len({game for game, _ in games}), totals, tuple(partial))


def _games(
    folder: Path, file: str, columns: dict[str, str]
) -> Iterator[tuple[str, str, str, str, Sequence[str]]]:
    """(year, game, player, team, counts) for each `value` row that counts, corrected by its `official` row."""
    rows = _rows(folder, file)
    header = next(rows)
    about, wanted = _columns(header, ("gid", "id", "team")), _columns(header, columns.values())
    kind, game_type, day = map(header.index, ("stattype", "gametype", "date"))
    can_differ = [name not in YES_OR_NO for name in columns]

    last = None
    for row in rows:
        if row[game_type] not in COUNTED:
            continue
        if row[kind] == "value":
            if last:
                yield last
            last = (row[day][:4], *about(row), wanted(row))
        elif row[kind] == "official":
            if last is None or about(row) != last[1:4]:
                raise RetrosheetError(f"The {file} file has an official row without its value row: {about(row)}.")
            corrected = [
                new if new and differs else old
                for old, new, differs in zip(last[4], wanted(row), can_differ, strict=True)
            ]
            last = (*last[:4], corrected)
    if last:
        yield last


def _columns(header: list[str], names: Iterable[str]) -> itemgetter:
    return itemgetter(*map(header.index, names))


def _rows(folder: Path, name: str) -> Iterator[list[str]]:
    with ZipFile(folder / f"{name}.zip") as archive, archive.open(f"{name}.csv") as file:
        yield from csv.reader(TextIOWrapper(file, encoding="utf-8", newline=""))
