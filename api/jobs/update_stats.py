"""The nightly stats, and counting them again from the saved files."""

import gzip
from collections.abc import Collection, Iterator
from datetime import date
from functools import partial

from django.conf import settings

from integrations.file_storage.r2 import Bucket
from integrations.natstat import games as box_scores
from integrations.natstat import rosters
from integrations.natstat.client import Client
from integrations.natstat.interstat import Interstat
from shared.errors import Unavailable
from stats import queries, services
from stats.models import RawFile
from stats.ports import RawStore
from stats.rules import MOST_STORED

SOURCE, KIND = "natstat", "games"


def raw_store() -> Bucket:
    """Where the original answers are kept."""
    return Bucket(settings.R2_ENDPOINT, settings.R2_RAW_BUCKET, settings.R2_RAW_KEY_ID, settings.R2_RAW_SECRET)


def update(days: Collection[date], interstat: Interstat, client: Client, store: RawStore) -> Iterator[str]:
    """Saves the finished games of these days. Says what changed, and how much is stored.

    NatStat is asked first, so days without games never wake the database.
    """
    playoffs, changed = {}, set()
    try:
        for level in rosters.LEVELS:
            for day in days:
                games = box_scores.day_file(interstat, level, day)
                if not games:
                    continue
                season = (level, day.year)
                if season not in playoffs:
                    playoffs[season] = box_scores.playoff_games(interstat, *season)
                body = box_scores.pack(games, playoffs[season])
                if file := services.keep_file(store, SOURCE, KIND, f"{level}/{day}", body):
                    yield from _save(file, body, client, changed)
    finally:
        # Also when a later day fails, because the days before it are saved.
        services.add_up_seasons(changed)
    yield from _wrong_levels(changed)
    if playoffs:
        yield _sizes(store)


def rebuild(days: Collection[date] | None, client: Client, store: RawStore) -> Iterator[str]:
    """Counts again from the saved files. Without days, only from those with something left to save."""
    changed = set()
    try:
        for file in queries.newest_files(KIND):
            if file.processed_at if days is None else _day(file) not in days:
                continue
            saved = store.read(file.storage_key)
            if saved is None:
                raise Unavailable(f"The file {file.storage_key} is gone.")
            yield from _save(file, gzip.decompress(saved.body), client, changed)
    finally:
        services.add_up_seasons(changed)
    yield from _wrong_levels(changed)
    yield _sizes(store)


def _save(file: RawFile, body: bytes, client: Client, changed: set[int]) -> Iterator[str]:
    level = file.source_key.partition("/")[0]
    games = box_scores.unpack(level, body)
    report = services.save_games(file, rosters.source(level), games, partial(rosters.find_player, client, level))
    changed.add(_day(file).year)
    yield (
        f"{file.source_key}: {report.games} games, {report.lines} lines. "
        f"{report.added} added, {report.changed} changed, {report.removed} removed"
    )
    yield from (f"  Not saved: {problem}" for problem in report.problems)


def _day(file: RawFile) -> date:
    return date.fromisoformat(file.source_key.partition("/")[2])


def _wrong_levels(seasons: Collection[int]) -> Iterator[str]:
    for season in sorted(seasons):
        for team in queries.teams_on_two_levels(season):
            yield f"{team} has games on two levels in {season}. Correct TEAM_LEVELS in integrations/natstat/games.py"


def _sizes(store: RawStore) -> str:
    return (
        f"The database has {queries.database_size() / 1e6:.0f} of {MOST_STORED / 1e6:.0f} MB, "
        f"and the raw files have {store.size() / 1e6:.1f} MB"
    )
