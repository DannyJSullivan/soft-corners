from django.db import connection
from django.db.models import Count

from stats.models import RawFile, StatSeason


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
