"""Every pitch of one level and day, from API v4. NatStat has them for the minors since 2026."""

import json
from collections.abc import Collection
from datetime import date

from integrations.natstat.client import Client, NatStatError
from stats.ports import Pitch


def day_file(client: Client, level: str, day: date, finished: Collection[str]) -> list[dict]:
    """The pitches of these games, as NatStat sent them. The rest of its answer has our key in it."""
    games = client.rows("pitchfx", level, day)
    return sorted((game for game in games if game["game-code"] in finished), key=lambda game: game["game-code"])


def pack(games: list[dict]) -> bytes:
    """What is saved. The same games always give the same bytes."""
    return json.dumps({"games": games}, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def unpack(body: bytes) -> list[Pitch]:
    try:
        # A game has its pitches beside its own fields, under their numbers.
        return [
            _pitch(game["game-code"], row)
            for game in json.loads(body)["games"]
            for name, row in game.items()
            if name.isdigit()
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise NatStatError(f"A pitch is not in the usual form: {error!r}") from error


def _pitch(game_id: str, row: dict) -> Pitch:
    x, y = (float(row["location"][name] or 0) for name in ("x", "y"))
    return Pitch(
        game_id=game_id,
        batter_id=row["batter"],
        pitcher_id=row["pitcher"],
        result=row["result"],
        # NatStat writes 0 for a location that it doesn't have, which would be far outside the zone.
        location=(x, y) if x and y else None,
    )
