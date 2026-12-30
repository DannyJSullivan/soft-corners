"""The nightly stats, and counting them again from the saved files."""

import gzip
from collections.abc import Collection, Iterator
from datetime import date
from functools import partial

from django.conf import settings

from integrations.file_storage.r2 import Bucket
from integrations.natstat import games as box_scores
from integrations.natstat import pitches as pitch_data
from integrations.natstat import rosters
from integrations.natstat.client import Client
from integrations.natstat.interstat import Interstat
from shared.errors import Unavailable
from stats import queries, services
from stats.models import GAMES, PITCHES, RawFile
from stats.ports import RawStore
from stats.rules import MOST_STORED

SOURCE = "natstat"


def raw_store() -> Bucket:
    """Where the original answers are kept."""
    return Bucket(settings.R2_ENDPOINT, settings.R2_RAW_BUCKET, settings.R2_RAW_KEY_ID, settings.R2_RAW_SECRET)


def update(days: Collection[date], interstat: Interstat, client: Client, store: RawStore) -> Iterator[str]:
    """Saves the finished games of these days. Says what changed, and how much is stored.

    NatStat is asked first, so days without games never wake the database.
    """
    playoffs, finished, changed = {}, {}, set()
    try:
        for level in rosters.LEVELS:
            for day in days:
                games = box_scores.day_file(interstat, level, day)
                if not games:
                    continue
                season = (level, day.year)
                if season not in playoffs:
                    playoffs[season] = box_scores.playoff_games(interstat, *season)
                finished[level, day] = {game["id"] for game in games}
                body = box_scores.pack(games, playoffs[season])
                if file := services.keep_file(store, SOURCE, GAMES, f"{level}/{day}", body):
                    yield from _save(file, body, client, changed)
        # After every game, because their lines have to be there, and so a problem here never costs a game.
        for (level, day), games in finished.items():
            yield from _update_pitches(level, day, games, client, store, changed)
    finally:
        # Also when a later day fails, because the days before it are saved.
        services.add_up_seasons(changed)
    yield from _wrong_levels(changed)
    if playoffs:
        yield _sizes(store)


def load_pitches(days: Collection[date], client: Client, store: RawStore) -> Iterator[str]:
    """Saves the pitches of days whose games are saved already, without Interstat."""
    changed = set()
    try:
        for file in queries.newest_files(GAMES):
            if _day(file) in days:
                games = {game.id for game in box_scores.unpack(_level(file), _read(store, file))}
                yield from _update_pitches(_level(file), _day(file), games, client, store, changed)
    finally:
        services.add_up_seasons(changed)
    yield _sizes(store)


def rebuild(days: Collection[date] | None, client: Client, store: RawStore) -> Iterator[str]:
    """Counts again from the saved files. Without days, only from those with something left to save."""
    changed = set()
    try:
        # Games first, because pitches are counted in the lines that they make.
        for kind in (GAMES, PITCHES):
            for file in queries.newest_files(kind):
                if file.processed_at if days is None else _day(file) not in days:
                    continue
                body = _read(store, file)
                if kind == GAMES:
                    yield from _save(file, body, client, changed)
                else:
                    yield _save_pitches(file, body, changed)
    finally:
        services.add_up_seasons(changed)
    yield from _wrong_levels(changed)
    yield _sizes(store)


def _save(file: RawFile, body: bytes, client: Client, changed: set[int]) -> Iterator[str]:
    level = _level(file)
    games = box_scores.unpack(level, body)
    report = services.save_games(file, rosters.source(level), games, partial(rosters.find_player, client, level))
    changed.add(_day(file).year)
    yield (
        f"{file.source_key}: {report.games} games, {report.lines} lines. "
        f"{report.added} added, {report.changed} changed, {report.removed} removed"
    )
    yield from (f"  Not saved: {problem}" for problem in report.problems)


def _update_pitches(
    level: str, day: date, finished: Collection[str], client: Client, store: RawStore, changed: set[int]
) -> Iterator[str]:
    """`finished` has the IDs of that day's games. Pitches of a game that isn't over have to wait."""
    games = pitch_data.day_file(client, level, day, finished)
    if len(games) < len(finished):
        yield f"{level}/{day}: NatStat has no pitches of {len(finished) - len(games)} games"
    if not games:
        return
    body = pitch_data.pack(games)
    if file := services.keep_file(store, SOURCE, PITCHES, f"{level}/{day}", body):
        yield _save_pitches(file, body, changed)


def _save_pitches(file: RawFile, body: bytes, changed: set[int]) -> str:
    report = services.save_swings(file, rosters.source(_level(file)), pitch_data.unpack(body))
    if report.changed:
        changed.add(_day(file).year)
    return (
        f"{file.source_key}: {report.pitches} pitches of {report.games} games, {report.skipped} without a location. "
        f"{report.changed} lines changed, {report.without_line} players have no line"
    )


def _read(store: RawStore, file: RawFile) -> bytes:
    saved = store.read(file.storage_key)
    if saved is None:
        raise Unavailable(f"The file {file.storage_key} is gone.")
    return gzip.decompress(saved.body)


def _level(file: RawFile) -> str:
    return file.source_key.partition("/")[0]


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
