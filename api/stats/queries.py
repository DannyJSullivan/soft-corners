from collections.abc import Mapping
from dataclasses import dataclass

from django.db import connection
from django.db.models import Count

from stats.models import RawFile, StatRole, StatSeason
from stats.ports import RETROSHEET


@dataclass(frozen=True)
class Season:
    """What a player did for one team in a season, without the playoffs."""

    season: int
    level: str
    team_id: int | None
    team: str
    role: StatRole
    games: int
    counts: Mapping[str, int]  # one that isn't there is zero
    partial: frozenset[str]  # counts that some of the games lack, so they are too low


def get_seasons(person_id: int) -> list[Season]:
    """Every season of a player, oldest first. This is the one place that chooses between two sources.

    Retrosheet's totals count for each MLB season that it has. NatStat then only adds what Retrosheet
    doesn't record, such as the number of pitches.
    """
    rows = list(
        StatSeason.objects.filter(person=person_id)
        .select_related("team")
        .order_by("season", "level", "team__name", "pk")
    )
    retrosheet = {(row.season, row.level) for row in rows if row.source == "retrosheet"}
    # By club, because the two can give it another name in the year that it changes.
    extra = {
        (row.season, row.level, row.team.franchise_id, row.role): _only_in_natstat(row)
        for row in rows
        if row.source == "natstat" and row.team and (row.season, row.level) in retrosheet
    }
    return [
        _season(row, extra.get((row.season, row.level, row.team.franchise_id, row.role), {}))
        if row.source == "retrosheet"
        else _season(row, {})
        for row in rows
        if row.source == "retrosheet" or (row.season, row.level) not in retrosheet
    ]


def _only_in_natstat(row: StatSeason) -> dict[str, int]:
    # By name, because a zero isn't stored: a count that Retrosheet's row lacks can be a zero.
    return {name: count for name, count in row.stats.items() if name not in RETROSHEET[row.role]}


def _season(row: StatSeason, extra: Mapping[str, int]) -> Season:
    counts = {name: count for name, count in row.stats.items() if name != "partial"}
    return Season(
        season=row.season,
        level=row.level,
        team_id=row.team_id,
        team=row.team.name if row.team else "",
        role=StatRole(row.role),
        games=row.games,
        counts=counts | extra,
        partial=frozenset(row.stats.get("partial", ())),
    )


def newest_files(kind: str) -> list[RawFile]:
    """The last file saved for each thing that was asked for, oldest day first within a level."""
    files = RawFile.objects.filter(kind=kind).order_by("source", "source_key", "-fetched_at", "-pk")
    return list(files.distinct("source", "source_key"))


def database_size() -> int:
    """The bytes of everything in the database, not only the stats."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_database_size(current_database())")
        return cursor.fetchone()[0]


def teams_on_two_levels(season: int) -> list[str]:
    """A team plays on one level, so these have the wrong one in some of their games."""
    seasons = StatSeason.objects.filter(source="natstat", season=season)
    teams = seasons.values("team__name").annotate(levels=Count("level", distinct=True)).filter(levels__gt=1)
    return sorted(teams.values_list("team__name", flat=True))
