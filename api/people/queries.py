from collections import defaultdict
from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date

from django.contrib.postgres.search import TrigramWordSimilarity
from django.db import connection, transaction
from django.db.models import Expression, Func, Q, QuerySet, Value

from people.models import Category, Person, PersonAlias, PersonExternalId, PersonTeamSeason, Team
from people.rules import (
    Candidate,
    KnownTeam,
    People,
    name_pattern,
    pick_team,
    roster_seasons,
    squash,
    team_candidates,
)

MLB_ID = "mlbam"
MISSPELLED = 0.4  # how alike Postgres must find two names. Its own default, 0.6, misses "otani".
SUMMARY_FIELDS = ("pk", "display_name", "birth_date", "first_year", "last_year")


@dataclass(frozen=True)
class PersonSummary:
    """Enough to tell people with the same name apart."""

    id: int
    name: str
    birth_date: date | None
    first_year: int | None
    last_year: int | None
    mlb_id: str | None = None
    teams: list[tuple[str, int]] = field(default_factory=list)  # (team, season), oldest first

    @property
    def seasons(self) -> str:
        """'Hillview Herons 2024, 2025; Springfield Owls 2025'"""
        by_team = {}
        for team, season in self.teams:
            by_team.setdefault(team, []).append(str(season))
        return "; ".join(f"{team} {', '.join(years)}" for team, years in by_team.items())

    @property
    def page_url(self) -> str:
        """Their page on MiLB.com, which majors players have too. "" = no MLB ID."""
        return f"https://www.milb.com/player/{self.mlb_id}" if self.mlb_id else ""


@dataclass(frozen=True)
class TeamMatch:
    team_id: int | None  # None = an admin has to decide
    candidates: list[int]  # best first


def norm(field: str | Expression) -> Func:
    return Func(field, function="norm")


def normed(texts: Collection[str]) -> dict[str, str]:
    """Each text as the database's norm() writes it, so accents are dropped by one rule."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT t, norm(t) FROM unnest(%s::text[]) t", [list(set(texts))])
        return dict(cursor.fetchall())


def missing_rosters(year: int) -> list[int]:
    """The seasons a release from this year needs that have no rosters yet."""
    seasons = roster_seasons(year)
    loaded = PersonTeamSeason.objects.filter(season__in=seasons).values_list("season", flat=True)
    return sorted(set(seasons) - set(loaded.distinct()))


def find_people(
    printed: Collection[tuple[str, str]], year: int, teams: dict[str, int] | None = None
) -> dict[tuple[str, str], list[Candidate]]:
    """Who each printed name and team could be, for a release from this year.

    `teams` says which team a printed team is. One that isn't there is looked up by its name.
    """
    teams = teams or {}
    plain = normed([text for pair in printed for text in pair])

    # Everyone, because spaces, punctuation and suffixes are compared in rules.py. That is about
    # 72,000 short rows, in two queries however many names there are.
    names = [
        *Person.objects.filter(merged_into=None).values_list("pk", norm("display_name")),
        *PersonAlias.objects.filter(person__merged_into=None).values_list("person_id", norm("alias")),
    ]
    printed_as, wanted = defaultdict(set), defaultdict(set)  # the printed names of each team, and each spelling
    for team in {team for _, team in printed}:
        if team in teams:
            printed_as[teams[team]].add(plain[team])
        else:
            wanted[squash(plain[team])].add(plain[team])
    for pk, name in Team.objects.values_list("pk", norm("name")):
        if squash(name) in wanted:
            printed_as[pk] |= wanted[squash(name)]
    rosters = PersonTeamSeason.objects.filter(
        team__in=printed_as, season__in=roster_seasons(year), person__merged_into=None
    ).values_list("team_id", "person_id")

    people = People(names, [(name, person) for team, person in rosters for name in printed_as[team]])
    return {(name, team): people.candidates(plain[name], plain[team]) for name, team in printed}


def find_teams(printed: Collection[str], category_id: int, year: int) -> dict[str, TeamMatch]:
    """Which team each printed one is, for a release from this year."""
    plain = normed(printed)
    fields = ("pk", norm("name"), "first_year", "last_year")
    teams = Team.objects.filter(franchise__category=category_id).order_by("pk")
    known = [KnownTeam(*row) for row in teams.values_list(*fields)]
    return {
        name: TeamMatch(pick_team(plain[name], known, year), team_candidates(plain[name], known))
        for name in printed
    }


def team_names(category_id: int) -> dict[int, str]:
    """Every team of a sport."""
    teams = Team.objects.filter(franchise__category=category_id).order_by("name", "pk")
    return dict(teams.values_list("pk", "name"))


def categories() -> list[tuple[int, str]]:
    return list(Category.objects.order_by("pk").values_list("pk", "name"))


def people_by_mlb_id(mlb_ids: Collection[str]) -> dict[str, int]:
    ids = PersonExternalId.objects.filter(source=MLB_ID, external_id__in=mlb_ids, person__merged_into=None)
    return dict(ids.values_list("external_id", "person_id"))


def people_by_source_id(source: str, ids: Collection[str]) -> dict[str, int]:
    """Who a source's own player IDs are."""
    rows = PersonExternalId.objects.filter(source=source, external_id__in=ids)
    return dict(rows.values_list("external_id", "person_id"))


def teams_by_source_id(source: str, ids: Collection[str], year: int) -> dict[str, int]:
    """Which team a source's own team IDs are, under the name each had in this year."""
    teams = Team.objects.filter(
        Q(last_year=None) | Q(last_year__gte=year),
        first_year__lte=year,
        franchise__franchiseexternalid__source=source,
        franchise__franchiseexternalid__external_id__in=ids,
    ).order_by("first_year")
    # The newest name comes last, so it wins when two share a year.
    return dict(teams.values_list("franchise__franchiseexternalid__external_id", "pk"))


def existing_people(person_ids: Collection[int]) -> set[int]:
    """Which of these can be linked to a card. Someone merged into another person can't."""
    return set(Person.objects.filter(pk__in=person_ids, merged_into=None).values_list("pk", flat=True))


def get_person(person_id: int) -> PersonSummary | None:
    """One person, without their MLB ID and teams. None = there is nobody, or they were merged into someone."""
    row = Person.objects.filter(pk=person_id, merged_into=None).values_list(*SUMMARY_FIELDS).first()
    return PersonSummary(*row) if row else None


def people_named(words: Sequence[str]) -> QuerySet[Person]:
    """Everyone with a name, or another spelling of it, in which each of these words starts a word."""
    if not words:
        return Person.objects.none()
    fits = Q()
    for word in words:
        fits &= Q(plain__regex=norm(Value(name_pattern(word))))
    named = Person.objects.annotate(plain=norm("display_name")).filter(fits).values("pk")
    spelled = PersonAlias.objects.annotate(plain=norm("alias")).filter(fits).values("person")
    return Person.objects.filter(pk__in=named.union(spelled), merged_into=None)


@contextmanager
def people_spelled_like(words: Sequence[str]) -> Iterator[QuerySet[Person]]:
    """Everyone with a name that looks like these words, and its `likeness`. Read them before leaving."""
    typed = norm(Value(" ".join(words)))
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)", [str(MISSPELLED)])
        people = Person.objects.annotate(plain=norm("display_name")).filter(merged_into=None)
        yield people.filter(plain__trigram_word_similar=typed).annotate(likeness=TrigramWordSimilarity(typed, "plain"))


def person_summaries(person_ids: Collection[int]) -> dict[int, PersonSummary]:
    ids = PersonExternalId.objects.filter(source=MLB_ID, person__in=person_ids)
    mlb_ids = dict(ids.values_list("person_id", "external_id"))
    people = {
        row[0]: PersonSummary(*row, mlb_id=mlb_ids.get(row[0]))
        for row in Person.objects.filter(pk__in=person_ids).values_list(*SUMMARY_FIELDS)
    }
    rows = PersonTeamSeason.objects.filter(person__in=person_ids).order_by("season", "team__name")
    for person, team, season in rows.values_list("person_id", "team__name", "season"):
        people[person].teams.append((team, season))
    return people
