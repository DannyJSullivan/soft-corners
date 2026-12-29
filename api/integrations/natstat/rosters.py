"""Rosters by team and season, from API v4. Interstat v2 can't list a minor league team's players."""

from collections.abc import Iterator
from datetime import date

from integrations.natstat.client import Client
from people.ports import Roster, RosterPlayer

LEVELS = ("mlb", "milb")


def source(level: str) -> str:
    """NatStat numbers players separately in MLB and the minors."""
    return f"natstat:{level}"


def rosters(client: Client, level: str, season: int) -> Iterator[Roster]:
    former_names = {row["code"]: row["aka"] for row in client.rows("teamcodes", level)}
    for team in client.rows("teams", level, season):
        # Only use a code from NatStat's own list. For one it doesn't know, such as ATH, it ignores
        # the season and answers with today's players.
        code = team["code"]
        yield Roster(
            team_id=team["id"],
            team_name=_name_in(season, team["full-name"], former_names.get(code, [])),
            franchise_name=team["full-name"],
            season=season,
            # Empty for a team that didn't exist yet, because the MLB list ignores the season.
            players=tuple(map(_player, client.rows("players", level, code, season))),
        )


def find_player(client: Client, level: str, source_id: str) -> RosterPlayer | None:
    """One player by NatStat's ID. Someone called up during the season can be missing from the rosters."""
    rows = client.rows("players", level, source_id)
    return next((_player(row) for row in rows if row["id"] == source_id), None)


def _name_in(season: int, today: str, former: list[dict]) -> str:
    for name in former:
        if int(name["start"]) <= season <= int(name["end"]):
            return name["name"]
    return today


def _player(row: dict) -> RosterPlayer:
    born = row.get("date-of-birth")
    return RosterPlayer(
        source_id=row["id"],
        mlb_id=row.get("code") or None,  # what NatStat calls a player's code is the MLB ID
        name=row["name"],
        birth_date=date.fromisoformat(born) if born else None,
    )
