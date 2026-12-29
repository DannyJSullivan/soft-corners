"""Box scores of one level and day, from Interstat v2."""

import json
from collections.abc import Collection
from datetime import date
from decimal import Decimal

from integrations.natstat.client import NatStatError
from integrations.natstat.interstat import Interstat
from stats.ports import BATTING, PITCHING, Game, GameLine, StatRole

# NatStat's own names for these leagues still have their levels from before 2021.
LEAGUE_LEVELS = {
    "INT": "AAA", "PCL": "AAA",
    "EAS": "AA", "SOU": "AA", "TEX": "AA",
    "MID": "A+", "NWL": "A+", "SAL": "A+",
    "CAL": "A", "CAR": "A", "FSL": "A",
}  # fmt: skip
# A game has its home team's league, and NatStat has no league or the wrong one for these teams.
# teams_on_two_levels in stats/queries.py finds the next one.
TEAM_LEVELS = {
    "794": "A+",  # Frederick Keys, no league
    "816": "A",  # Hickory Crawdads, listed in the South Atlantic League
    "2064144": "A+",  # Hub City Spartanburgers, listed in the Carolina League
}
# The most games that one answer may have. Without it, NatStat stops at 100.
MOST = 500


def playoff_games(client: Interstat, level: str, season: int) -> frozenset[str]:
    """The IDs of a season's playoff games. Nothing in a game itself tells them apart."""
    answer = client.get(f"bracket/{level}/{season}")
    series = _values(answer["bracket"]) if answer else []
    return frozenset(game["id"] for one in series for game in one["games"])


def day_file(client: Interstat, level: str, day: date) -> list[dict]:
    """The finished games of a day, as NatStat sent them. The rest of its answer has account details."""
    answer = client.get(f"game/{level}/{day},{MOST}")
    games = _values(answer["games"]) if answer else []
    return sorted((game for game in games if game["status"] == "Final"), key=lambda game: game["id"])


def pack(games: list[dict], playoffs: Collection[str]) -> bytes:
    """What is saved. It has everything that `unpack` needs, and the same games always give the same bytes."""
    content = {"games": games, "playoff_games": [game["id"] for game in games if game["id"] in playoffs]}
    return json.dumps(content, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def unpack(level: str, body: bytes) -> list[Game]:
    content = json.loads(body)
    playoffs = set(content["playoff_games"])
    try:
        return [_game(level, game, game["id"] in playoffs) for game in content["games"]]
    except (KeyError, ValueError, ArithmeticError) as error:
        raise NatStatError(f"A game of {level} is not in the usual form: {error!r}") from error


def _values(rows: dict | list) -> list[dict]:
    """An empty answer can be a list, and any other is keyed by ID."""
    return list(rows.values()) if isinstance(rows, dict) else rows


def _game(level: str, game: dict, postseason: bool) -> Game:
    home = game["home"]["id"]
    return Game(
        id=game["id"],
        played_on=date.fromisoformat(game["game_day"]),
        level="MLB" if level == "mlb" else TEAM_LEVELS.get(home) or LEAGUE_LEVELS.get(game["league"], ""),
        postseason=postseason,
        lines=tuple(map(_line, game["player_performances"])),
    )


def _line(row: dict) -> GameLine:
    role = {"B": StatRole.BATTING, "P": StatRole.PITCHING}[row["player_type"]]
    counts = dict(row["stats"])
    if role == StatRole.PITCHING:
        counts |= {"OUTS": _outs(counts["IP"]), "GS": row["starter"] == "Y"}
    names = BATTING if role == StatRole.BATTING else PITCHING
    return GameLine(
        player_id=row["player_id"],
        player_name=row["player"],
        team_id=row["team_id"],
        role=role,
        counts={name: int(counts[name]) for name in names},
        perf_score=Decimal(row["perf_score"]) if row["perf_score"] else None,
    )


def _outs(innings: str) -> int:
    """NatStat writes five innings and two outs as 5.2."""
    whole, _, rest = innings.partition(".")
    if rest not in ("", "0", "1", "2"):
        raise ValueError(f"{innings} innings")
    return int(whole) * 3 + int(rest or 0)
