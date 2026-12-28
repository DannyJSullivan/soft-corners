from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date

from django.db import connection
from django.db.models import Func

from people.models import Person, PersonAlias, PersonExternalId, PersonTeamSeason, Team
from people.rules import Candidate, People, roster_seasons, squash

MLB_ID = "mlbam"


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


def norm(field_name: str) -> Func:
    return Func(field_name, function="norm")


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


def find_people(printed: Collection[tuple[str, str]], year: int) -> dict[tuple[str, str], list[Candidate]]:
    """Who each printed name and team could be, for a release from this year."""
    plain = normed([text for pair in printed for text in pair])

    # Everyone, because spaces, punctuation and suffixes are compared in rules.py. That is about
    # 72,000 short rows, in two queries however many names there are.
    names = [
        *Person.objects.filter(merged_into=None).values_list("pk", norm("display_name")),
        *PersonAlias.objects.filter(person__merged_into=None).values_list("person_id", norm("alias")),
    ]
    wanted = {squash(plain[team]) for _, team in printed}
    teams = {pk: name for pk, name in Team.objects.values_list("pk", norm("name")) if squash(name) in wanted}
    rosters = PersonTeamSeason.objects.filter(
        team__in=teams, season__in=roster_seasons(year), person__merged_into=None
    ).values_list("team_id", "person_id")

    people = People(names, [(teams[team], person) for team, person in rosters])
    return {(name, team): people.candidates(plain[name], plain[team]) for name, team in printed}


def person_summaries(person_ids: Collection[int]) -> dict[int, PersonSummary]:
    fields = ("pk", "display_name", "birth_date", "first_year", "last_year")
    ids = PersonExternalId.objects.filter(source=MLB_ID, person__in=person_ids)
    mlb_ids = dict(ids.values_list("person_id", "external_id"))
    people = {
        row[0]: PersonSummary(*row, mlb_id=mlb_ids.get(row[0]))
        for row in Person.objects.filter(pk__in=person_ids).values_list(*fields)
    }
    rows = PersonTeamSeason.objects.filter(person__in=person_ids).order_by("season", "team__name")
    for person, team, season in rows.values_list("person_id", "team__name", "season"):
        people[person].teams.append((team, season))
    return people
