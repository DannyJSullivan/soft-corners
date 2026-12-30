"""Saves original answers and turns them into stats. Doing the same again changes nothing."""

import gzip
import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field

from django.db import connection, transaction
from django.utils import timezone

from people.ports import RosterPlayer
from people.queries import people_by_mlb_id, people_by_source_id, teams_by_source_id
from people.services import link_players
from shared.errors import Refused
from stats.models import PITCHES, RawFile, StatLine, StatRole
from stats.ports import Game, GameLine, Pitch, RawStore, SeasonLine
from stats.queries import database_size
from stats.rules import STOP_AT, count_pitch

BATCH = 2000
COMPARED = ("played_on", "level", "team_id", "postseason", "perf_score", "stats")


@dataclass
class GamesReport:
    games: int = 0
    lines: int = 0
    added: int = 0
    changed: int = 0
    removed: int = 0
    # Lines that aren't saved, and why. The file keeps them, so they can be saved later.
    problems: list[str] = field(default_factory=list)


@dataclass
class SwingsReport:
    games: int
    pitches: int
    skipped: int = 0  # pitches without a location
    changed: int = 0  # lines
    without_line: int = 0  # players, because a box score can leave out a batter without an at-bat


@dataclass
class SeasonReport:
    added: int = 0
    changed: int = 0
    removed: int = 0
    # Lines of players we don't have. They aren't saved.
    unknown: list[SeasonLine] = field(default_factory=list)


def keep_file(store: RawStore, source: str, kind: str, source_key: str, body: bytes) -> RawFile | None:
    """Saves an original answer, unless it is the one we have. None = there is nothing to do with it."""
    sha256 = hashlib.sha256(body).hexdigest()
    asked = {"source": source, "kind": kind, "source_key": source_key}
    newest = RawFile.objects.filter(**asked).order_by("-fetched_at", "-pk").first()
    if newest and newest.sha256 == sha256:
        return None if newest.processed_at else newest
    name = f"{source}/{kind}/{source_key}/{sha256[:16]}.json.gz"
    # The file goes first, so no row ever points at one that isn't there.
    store.save_file(name, gzip.compress(body, mtime=0))
    file, _ = RawFile.objects.update_or_create(
        **asked,
        sha256=sha256,
        # An answer can go back to what it was before. Then the older file is the newest again.
        defaults={"storage_key": name, "fetched_at": timezone.now(), "processed_at": None},
    )
    return file


def save_games(
    file: RawFile, source: str, games: Collection[Game], find_player: Callable[[str], RosterPlayer | None]
) -> GamesReport:
    """Makes the lines of these games match the file.

    `source` is the one that numbers the players and teams. `find_player` asks it about a player we
    don't know, which is one call each.
    """
    _stop_when_full(_kept(file))
    report = GamesReport(games=len(games), lines=sum(len(game.lines) for game in games))
    wanted = _lines(source, games, find_player, report)
    with transaction.atomic():
        saved = {
            (line.game_id, line.person_id, line.role): line
            for line in StatLine.objects.filter(source=source, game_id__in=[game.id for game in games]).defer("swings")
        }
        new = [line for key, line in wanted.items() if key not in saved]
        changed = [line for key, line in wanted.items() if key in saved and _differ(line, saved[key])]
        StatLine.objects.bulk_create(
            [*new, *changed],
            batch_size=BATCH,
            update_conflicts=True,
            unique_fields=["source", "game_id", "person", "role"],
            update_fields=["played_on", "level", "team", "postseason", "perf_score", "stats"],
        )
        gone = [line.pk for key, line in saved.items() if key not in wanted]
        if gone:
            StatLine.objects.filter(pk__in=gone).delete()
        file.processed_at = None if report.problems else timezone.now()
        file.save(update_fields=["processed_at"])
        if new:
            # The new lines have no swings yet, so that day's pitches have to be counted again.
            RawFile.objects.filter(source=file.source, kind=PITCHES, source_key=file.source_key).update(
                processed_at=None
            )
    report.added, report.changed, report.removed = len(new), len(changed), len(gone)
    return report


def save_swings(file: RawFile, source: str, pitches: Collection[Pitch]) -> SwingsReport:
    """Makes the swings in the lines of these games match the file. The lines have to be there already."""
    _stop_when_full(_kept(file))
    games = {pitch.game_id for pitch in pitches}
    located = [pitch for pitch in pitches if pitch.location]
    counts = defaultdict(Counter)
    for pitch in located:
        names = count_pitch(pitch.result, *pitch.location)
        counts[pitch.game_id, pitch.batter_id, StatRole.BATTING].update(names)
        counts[pitch.game_id, pitch.pitcher_id, StatRole.PITCHING].update(names)
    people = people_by_mlb_id({player for _, player, _ in counts})
    rows = [
        {"game_id": game, "person_id": people.get(player), "role": role, "swings": count}
        for (game, player, role), count in counts.items()
    ]
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(SAVE_SWINGS, {"source": source, "games": list(games), "rows": json.dumps(rows)})
            changed, without_line = cursor.fetchone()
        file.processed_at = timezone.now()
        file.save(update_fields=["processed_at"])
    return SwingsReport(len(games), len(pitches), len(pitches) - len(located), changed, without_line)


# One statement, so the counts go to the database once and no line comes back.
SAVE_SWINGS = """
WITH wanted AS (
    SELECT * FROM jsonb_to_recordset(%(rows)s::jsonb)
        AS line (game_id text, person_id bigint, role text, swings jsonb)
), found AS (
    SELECT line.id, wanted.swings, line.swings IS DISTINCT FROM wanted.swings AS differs
    FROM stat_line AS line LEFT JOIN wanted USING (game_id, person_id, role)
    WHERE line.source = %(source)s AND line.game_id = ANY(%(games)s)
), changed AS (
    UPDATE stat_line SET swings = found.swings FROM found WHERE stat_line.id = found.id AND found.differs
    RETURNING 1
)
SELECT
    (SELECT count(*) FROM changed),
    (SELECT count(*) FROM wanted) - (SELECT count(*) FROM found WHERE swings IS NOT NULL)
"""


def add_up_seasons(seasons: Collection[int]) -> None:
    """The only place that writes season totals of games. Playoff games don't count toward them."""
    if not seasons:
        return  # without waking the database
    with transaction.atomic(), connection.cursor() as cursor:
        for season in sorted(seasons):
            cursor.execute(ADD_UP, {"season": season})


# In the database, because the lines of a season are too many to fetch. G is each line counting itself.
ADD_UP = """
WITH counts AS (
    SELECT person_id, level, team_id, role, count.key AS name, sum(count.value::int) AS total
    FROM stat_line, jsonb_each_text(stats || coalesce(swings, '{}') || '{"G": 1}') AS count
    WHERE source LIKE 'natstat:%%' AND NOT postseason
        AND played_on >= make_date(%(season)s, 1, 1) AND played_on < make_date(%(season)s + 1, 1, 1)
    GROUP BY 1, 2, 3, 4, 5
), totals AS (
    SELECT person_id, level, team_id, role, jsonb_object_agg(name, total) AS stats
    FROM counts GROUP BY 1, 2, 3, 4
), saved AS (
    INSERT INTO stat_season (person_id, source, season, level, team_id, role, games, stats)
    SELECT person_id, 'natstat', %(season)s, level, team_id, role, (stats->>'G')::int, stats - 'G' FROM totals
    ON CONFLICT ON CONSTRAINT stat_season_key DO UPDATE SET games = excluded.games, stats = excluded.stats
    WHERE (stat_season.games, stat_season.stats) IS DISTINCT FROM (excluded.games, excluded.stats)
)
DELETE FROM stat_season AS old
WHERE source = 'natstat' AND season = %(season)s AND NOT EXISTS (
    SELECT FROM totals
    WHERE totals.person_id = old.person_id AND totals.level = old.level AND totals.role = old.role
        AND totals.team_id IS NOT DISTINCT FROM old.team_id
)
"""


def save_seasons(
    source: str, id_source: str, season: int, lines: Collection[SeasonLine], teams: Mapping[str, int]
) -> SeasonReport:
    """Makes a source's totals of one MLB season match these lines, which have to be all of them.

    `id_source` is the one that numbers the players. `teams` has the team of each name.
    """
    _stop_when_full("The seasons before this one are saved, so load them all again once there is room.")
    people = people_by_source_id(id_source, {line.player_id for line in lines})
    rows = [
        {
            "person_id": people[line.player_id],
            "team_id": teams[line.team_name],
            "role": line.role,
            "games": line.games,
            "stats": _without_zeros(line.counts) | ({"partial": line.partial} if line.partial else {}),
        }
        for line in lines
        if line.player_id in people
    ]
    with connection.cursor() as cursor:
        cursor.execute(SAVE_SEASON, {"source": source, "season": season, "rows": json.dumps(rows)})
        added, changed, removed = cursor.fetchone()
    return SeasonReport(added, changed, removed, [line for line in lines if line.player_id not in people])


# One statement, so the rows go to the database once and none come back.
SAVE_SEASON = """
WITH wanted AS (
    SELECT * FROM jsonb_to_recordset(%(rows)s::jsonb)
        AS line (person_id bigint, team_id bigint, role text, games int, stats jsonb)
), saved AS (
    INSERT INTO stat_season (person_id, source, season, level, team_id, role, games, stats)
    SELECT person_id, %(source)s, %(season)s, 'MLB', team_id, role, games, stats FROM wanted
    ON CONFLICT ON CONSTRAINT stat_season_key DO UPDATE SET games = excluded.games, stats = excluded.stats
    WHERE (stat_season.games, stat_season.stats) IS DISTINCT FROM (excluded.games, excluded.stats)
    RETURNING old.id IS NULL AS added
), removed AS (
    DELETE FROM stat_season AS saved_before
    WHERE source = %(source)s AND season = %(season)s AND NOT EXISTS (
        SELECT FROM wanted
        WHERE wanted.person_id = saved_before.person_id AND wanted.role = saved_before.role
            AND wanted.team_id = saved_before.team_id
    )
    RETURNING 1
)
SELECT count(*) FILTER (WHERE added), count(*) FILTER (WHERE NOT added), (SELECT count(*) FROM removed) FROM saved
"""


def _stop_when_full(advice: str) -> None:
    if (size := database_size()) >= STOP_AT:
        raise Refused(
            f"The database has {size / 1e6:.0f} MB, and game stats stop at {STOP_AT / 1e6:.0f}. {advice}"
        )


def _kept(file: RawFile) -> str:
    return f"The file of {file.source_key} is kept, so rebuild_stats can count it once there is room."


def _without_zeros(counts: Mapping[str, int]) -> dict[str, int]:
    return {name: count for name, count in counts.items() if count != 0}


def _lines(
    source: str, games: Collection[Game], find_player: Callable[[str], RosterPlayer | None], report: GamesReport
) -> dict[tuple[str, int, str], StatLine]:
    rows = [(game, line) for game in games for line in game.lines]
    people = _people(source, {line.player_id for _, line in rows}, find_player)
    teams = {}
    for year in {game.played_on.year for game in games}:
        ids = {line.team_id for game, line in rows if game.played_on.year == year}
        teams |= {(year, team_id): pk for team_id, pk in teams_by_source_id(source, ids, year).items()}

    wanted, problems = {}, set()
    for game, line in rows:
        person = people.get(line.player_id)
        team = teams.get((game.played_on.year, line.team_id))
        key = (game.id, person, line.role)
        if problem := _problem(game, line, person, team, key in wanted):
            problems.add(problem)
            continue
        wanted[key] = StatLine(
            person_id=person,
            source=source,
            game_id=game.id,
            played_on=game.played_on,
            level=game.level,
            team_id=team,
            role=line.role,
            postseason=game.postseason,
            perf_score=line.perf_score,
            stats=_without_zeros(line.counts),
        )
    report.problems = sorted(problems)
    return wanted


def _people(
    source: str, ids: Collection[str], find_player: Callable[[str], RosterPlayer | None]
) -> dict[str, int]:
    people = people_by_source_id(source, ids)
    found = [player for unknown in sorted(set(ids) - set(people)) if (player := find_player(unknown))]
    return people | link_players(source, found) if found else people


def _problem(game: Game, line: GameLine, person: int | None, team: int | None, twice: bool) -> str:
    if not game.level:
        return f"Game {game.id} has no known level"
    if team is None:
        return f"Team {line.team_id} is unknown. Load the rosters of {game.played_on.year}"
    if person is None:
        return f"{line.player_name} ({line.player_id}) has no MLB ID"
    if twice:
        return f"{line.player_name} ({line.player_id}) is in game {game.id} under two IDs"
    return ""


def _differ(line: StatLine, saved: StatLine) -> bool:
    return any(getattr(line, name) != getattr(saved, name) for name in COMPARED)
