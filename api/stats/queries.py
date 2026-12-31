from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import connection
from django.db.models import Case, Count, F, OuterRef, QuerySet, Subquery, When
from django.db.models.functions import TruncYear
from django.utils import timezone

from catalog.queries import with_cards
from catalog.rules import plain_words
from people.models import Person
from people.queries import get_person, people_named, people_spelled_like
from stats import rules
from stats.models import RawFile, StatLine, StatRole, StatSeason
from stats.ports import RETROSHEET
from stats.rules import Counts, Milestone, Stat, add_up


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


@dataclass(frozen=True)
class StatColumn:
    name: str
    meaning: str


@dataclass(frozen=True)
class StatRow:
    name: str  # 'Last 7 days', or the year in the table of seasons
    values: list[str | None]  # as the page writes them, one for each column. None = it can't be worked out.
    # These three are only for the table of seasons.
    team: str = ""
    level: str = ""
    part: bool = False  # one team of a season that has a row for all of them


@dataclass(frozen=True)
class StatTable:
    columns: list[StatColumn]
    rows: list[StatRow]
    gaps: bool  # some games lack a count, so a value is missing or ends in a plus sign


@dataclass(frozen=True)
class ChartPoint:
    day: date  # of a game
    value: str  # for the days up to it


@dataclass(frozen=True)
class SeasonChart:
    """One number through a season, each time for the last few days."""

    stat: str
    days: int  # that each point covers
    season: int
    level: str
    season_value: str | None  # for the whole season at this level
    points: list[ChartPoint]  # at least two, oldest first


@dataclass(frozen=True)
class RoleStats:
    role: StatRole
    last_game: date | None  # that the recent days count back from. None = there are no recent days.
    main: StatTable
    swings: StatTable | None
    advanced: StatTable
    seasons: StatTable
    chart: SeasonChart | None
    milestone: Milestone | None  # only for someone who still plays


@dataclass(frozen=True)
class PlayerPage:
    id: int
    name: str
    birth_date: date | None
    last_season: int | None
    teams: list[str]  # in that season, the highest level first
    roles: list[RoleStats]  # the one they have more of first


def get_player(person_id: int) -> PlayerPage | None:
    """Everything that the public page of a player shows, in three queries."""
    person = get_person(person_id)
    if person is None:
        return None
    seasons = sorted(get_seasons(person_id), key=lambda s: (-s.season, _rank(s.level)))  # keeps the teams in order
    lines = _season_lines(person_id)
    by_role = {role: [season for season in seasons if season.role == role] for role in StatRole}
    by_role = {role: found for role, found in by_role.items() if found}
    # A pitcher can have games as a hitter without ever coming to the plate.
    roles = [role for role, found in by_role.items() if any(s.counts or s.partial for s in found)] or list(by_role)
    roles.sort(key=lambda role: -rules.batters(role, add_up(map(_counts, by_role[role]))))
    last_season = seasons[0].season if seasons else None
    return PlayerPage(
        id=person.id,
        name=person.name,
        birth_date=person.birth_date,
        last_season=last_season,
        teams=list(dict.fromkeys(s.team for s in seasons if s.season == last_season and s.team)),
        roles=[_role_stats(role, by_role[role], lines) for role in roles],
    )


def _rank(level: str) -> int:
    return rules.LEVELS.index(level)


def _counts(season: Season) -> Counts:
    return rules.season_counts(season.season, season.games, season.counts, season.partial)


def _season_lines(person_id: int) -> list[StatLine]:
    """The games of a player's last season, newest first. None at all when the last one is too long ago."""
    lines = StatLine.objects.filter(person=person_id, postseason=False).order_by("-played_on")
    last = Subquery(lines.values("played_on")[:1])
    found = list(
        lines.filter(played_on__gte=TruncYear(last)).only("played_on", "level", "role", "stats", "swings")
    )
    too_old = timezone.now().date() - timedelta(days=rules.RECENT_UNTIL)
    return found if found and found[0].played_on >= too_old else []


@dataclass(frozen=True)
class _Period:
    """What becomes one row of a table."""

    name: str
    counts: Counts
    team: str = ""
    level: str = ""
    part: bool = False


def _role_stats(role: StatRole, seasons: Sequence[Season], lines: Sequence[StatLine]) -> RoleStats:
    """`seasons` has the newest and the highest level first, and `lines` those of both roles."""
    by_season = defaultdict(list)
    for season in seasons:
        by_season[season.season, season.level].append(season)
    totals = {key: add_up(map(_counts, teams)) for key, teams in by_season.items()}
    last_season = seasons[0].season
    latest = {level: total for (year, level), total in totals.items() if year == last_season}
    recent = {days: _last_days(days, role, lines) for days in rules.RECENT}
    month = recent[max(rules.RECENT)]

    only_mlb = {*month, *latest} == {"MLB"}

    def periods(name: str, by_level: Mapping[str, Counts]) -> list[_Period]:
        return [_Period(name if only_mlb else f"{name}, {level}", counts) for level, counts in by_level.items()]

    this_season = periods(f"{last_season} season", latest)
    last_month = periods(f"Last {max(rules.RECENT)} days", month)
    mlb = [total for (_, level), total in totals.items() if level == "MLB"]
    career = [_Period("MLB career", add_up(mlb))] if mlb else []
    milestone = rules.next_milestone(role, career[0].counts) if lines and career else None
    return RoleStats(
        role=role,
        last_game=lines[0].played_on if month else None,
        main=_table(
            rules.MAIN[role],
            [
                *(period for days, levels in recent.items() for period in periods(f"Last {days} days", levels)),
                *this_season,
                *career,
            ],
        ),
        swings=_swings(role, [*last_month, *this_season]),
        advanced=_table(rules.ADVANCED[role], [*last_month, *this_season, *career]),
        seasons=_table(
            rules.MAIN[role],
            [row for key, teams in by_season.items() for row in _season_rows(teams, totals[key])],
        ),
        chart=_chart(role, lines, totals),
        milestone=milestone,
    )


def _last_days(days: int, role: StatRole, lines: Sequence[StatLine]) -> dict[str, Counts]:
    """A player's counts at each level, the highest first. Counted from the last game in either role."""
    by_level = defaultdict(list)
    for line in lines:
        if line.role == role and line.played_on > lines[0].played_on - timedelta(days=days):
            by_level[line.level].append(_line_counts(line))
    return {level: add_up(by_level[level]) for level in sorted(by_level, key=_rank)}


def _line_counts(line: StatLine) -> Counts:
    return Counts({**line.stats, **(line.swings or {}), "G": 1})


def _chart(
    role: StatRole, lines: Sequence[StatLine], totals: Mapping[tuple[int, str], Counts]
) -> SeasonChart | None:
    """At the level they played last, or before that when there is too little to draw, as after one game there."""
    stat, length = rules.charted(role), timedelta(days=rules.CHART_DAYS)
    by_level = defaultdict(list)
    for line in lines:
        if line.role == role:
            by_level[line.level].append((line.played_on, _line_counts(line)))
    for level, games in by_level.items():  # in the order of `lines`, so the last one comes first
        first = games[-1][0]
        values = {
            day: stat.write(add_up(counts for played_on, counts in games if day - length < played_on <= day)).text
            for day in sorted({day for day, _ in games})
            if day >= first + length  # before that, a point would cover fewer days
        }
        points = [ChartPoint(day, value) for day, value in values.items() if value is not None]
        if len(points) > 1:
            total = totals.get((first.year, level))
            season_value = stat.write(total).text if total else None
            return SeasonChart(stat.name, rules.CHART_DAYS, first.year, level, season_value, points)
    return None


def _swings(role: StatRole, periods: Collection[_Period]) -> StatTable | None:
    counted = [period for period in periods if rules.has_pitches(period.counts)]
    if not counted:
        return None
    who = "hitter" if role == StatRole.BATTING else "pitcher"
    counted.append(_Period(f"Typical MLB {who}", Counts(rules.TYPICAL_SWINGS)))
    return _table(rules.SWINGS, counted)


def _season_rows(teams: Sequence[Season], total: Counts) -> list[_Period]:
    """One level of a season. Several teams get a row for all of them first."""
    traded = len(teams) > 1
    rows = [_Period(str(s.season), _counts(s), s.team, s.level, part=traded) for s in teams]
    if traded:
        rows.insert(0, _Period(rows[0].name, total, f"{len(teams)} teams", rows[0].level))
    return rows


def _table(stats: Sequence[Stat], periods: Collection[_Period]) -> StatTable:
    written = [(period, [stat.write(period.counts) for stat in stats]) for period in periods]
    return StatTable(
        columns=[StatColumn(stat.name, stat.meaning) for stat in stats],
        rows=[
            StatRow(period.name, [value.text for value in values], period.team, period.level, period.part)
            for period, values in written
        ],
        gaps=any(value.gap for _, values in written for value in values),
    )


# --- finding a player ------------------------------------------------------------------

PAGE_SIZE = 25
MOST_NEAREST = 10


@dataclass(frozen=True)
class FoundPlayer:
    id: int
    name: str
    birth_date: date | None
    first_year: int | None  # as a professional, for someone without stats here
    last_year: int | None
    last_season: int | None  # that has stats here
    teams: list[str]  # in that season, the highest level first
    cards: int  # in the catalog


@dataclass(frozen=True)
class FoundPlayers:
    players: list[FoundPlayer]
    count: int
    page_count: int
    nearest: bool  # True = nobody is called that, and these names look like it


def search_players(text: str, page: int = 1) -> FoundPlayers:
    """One page of the people with this name: those with cards first, then the longest careers."""
    words = plain_words(text).split()
    people = people_named(words)
    count = people.count()
    if count:
        start = (page - 1) * PAGE_SIZE
        players = _described(with_cards(people).order_by(*_LIKELY_FIRST)[start : start + PAGE_SIZE])
        return FoundPlayers(players, count, -(-count // PAGE_SIZE), nearest=False)
    with people_spelled_like(words) as people:
        nearest = _described(with_cards(people).order_by(_LIKELY_FIRST[0], "-likeness", "pk")[:MOST_NEAREST])
    return FoundPlayers(nearest, len(nearest), min(len(nearest), 1), nearest=True)


_LIKELY_FIRST = (
    Case(When(cards__gt=0, then=0), default=1),
    (F("last_year") - F("first_year")).desc(nulls_last=True),
    F("last_year").desc(nulls_last=True),
    "display_name",
    "pk",
)


def _described(people: QuerySet[Person]) -> list[FoundPlayer]:
    people = list(people)
    newest = StatSeason.objects.filter(person=OuterRef("person")).order_by("-season")
    rows = StatSeason.objects.filter(person__in=people, season=Subquery(newest.values("season")[:1]))
    seasons, teams = {}, defaultdict(list)
    for person, season, level, team in rows.values_list("person", "season", "level", "team__name"):
        seasons[person] = season
        if team:
            teams[person].append((_rank(level), team))
    return [
        FoundPlayer(
            id=person.pk,
            name=person.display_name,
            birth_date=person.birth_date,
            first_year=person.first_year,
            last_year=person.last_year,
            last_season=seasons.get(person.pk),
            teams=list(dict.fromkeys(team for _, team in sorted(teams[person.pk]))),
            cards=person.cards,
        )
        for person in people
    ]


# --- the nightly jobs ------------------------------------------------------------------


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
