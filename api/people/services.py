"""Loads people and rosters, and saves spellings. Loading the same data again adds nothing."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Max, Min, Q

from people.models import (
    Category,
    Franchise,
    FranchiseExternalId,
    Person,
    PersonAlias,
    PersonExternalId,
    PersonTeamSeason,
    Team,
)
from people.ports import RegisterPerson, Roster, RosterPlayer
from people.queries import MLB_ID, normed
from people.rules import squash

RETROSHEET_ID = "retro"

BATCH = 5000


@dataclass
class RegisterReport:
    people_added: int = 0
    people_updated: int = 0


@dataclass
class RosterReport:
    people_added: int = 0
    teams_added: int = 0
    roster_rows_added: int = 0
    # These need a person to look at them.
    without_mlb_id: list[str] = field(default_factory=list)
    id_conflicts: list[str] = field(default_factory=list)


def load_register(entries: Iterable[RegisterPerson]) -> RegisterReport:
    """Adds new people, and brings birth dates and years up to date. Names are never overwritten."""
    by_mlb_id = {entry.mlb_id: entry for entry in entries}

    with transaction.atomic():
        known = {
            row.external_id: row.person
            for row in PersonExternalId.objects.filter(source=MLB_ID).select_related("person")
        }
        changed = [
            person
            for mlb_id, person in known.items()
            if mlb_id in by_mlb_id and _bring_up_to_date(person, by_mlb_id[mlb_id])
        ]
        Person.objects.bulk_update(changed, ["birth_date", "first_year", "last_year"], batch_size=BATCH)

        new = {
            mlb_id: Person(
                display_name=entry.name,
                birth_date=entry.birth_date,
                first_year=entry.first_year,
                last_year=entry.last_year,
            )
            for mlb_id, entry in by_mlb_id.items()
            if mlb_id not in known
        }
        _add_people(new)

        people = known | new
        _add_external_ids(
            RETROSHEET_ID,
            {
                entry.retrosheet_id: people[mlb_id].pk
                for mlb_id, entry in by_mlb_id.items()
                if entry.retrosheet_id
            },
        )
    return RegisterReport(people_added=len(new), people_updated=len(changed))


def load_rosters(category: str, source: str, rosters: Iterable[Roster]) -> RosterReport:
    """Saves who played where. A player is linked on the MLB ID alone, never on a name."""
    rosters = [roster for roster in rosters if roster.players]
    report = RosterReport()

    with transaction.atomic():
        teams = _save_teams(category, source, rosters, report)
        people = _save_players(source, [p for roster in rosters for p in roster.players], report)

        wanted = {
            (people[player.mlb_id], teams[roster.team_id, roster.team_name].pk, roster.season)
            for roster in rosters
            for player in roster.players
            if player.mlb_id
        }
        saved = PersonTeamSeason.objects.filter(
            team__in={team for _, team, _ in wanted}, season__in={season for _, _, season in wanted}
        ).values_list("person_id", "team_id", "season")
        new = sorted(wanted - set(saved))
        PersonTeamSeason.objects.bulk_create(
            [PersonTeamSeason(person_id=person, team_id=team, season=season) for person, team, season in new],
            batch_size=BATCH,
        )
        report.roster_rows_added = len(new)

        _set_team_years({team.franchise_id for team in teams.values()})
    return report


def add_spelling(person: Person, spelling: str) -> None:
    """Saves another way to write this person's name, unless it only differs in punctuation."""
    known = [person.display_name, *person.personalias_set.values_list("alias", flat=True)]
    plain = {text: squash(name) for text, name in normed([spelling, *known]).items()}
    if plain[spelling] not in {plain[name] for name in known}:
        PersonAlias.objects.create(person=person, alias=spelling)


def remove_spelling(person_id: int, spelling: str) -> None:
    """For a spelling saved by mistake. If a roster uses it too, load_rosters adds it again."""
    PersonAlias.objects.filter(person=person_id, alias=spelling).delete()


def _bring_up_to_date(person: Person, entry: RegisterPerson) -> bool:
    changed = False
    for name in ("birth_date", "first_year", "last_year"):
        value = getattr(entry, name)
        if value is not None and value != getattr(person, name):
            setattr(person, name, value)
            changed = True
    return changed


def _add_people(by_mlb_id: dict[str, Person]) -> None:
    Person.objects.bulk_create(by_mlb_id.values(), batch_size=BATCH)
    PersonExternalId.objects.bulk_create(
        [
            PersonExternalId(person=person, source=MLB_ID, external_id=mlb_id)
            for mlb_id, person in by_mlb_id.items()
        ],
        batch_size=BATCH,
    )


def _add_external_ids(source: str, person_ids: dict[str, int]) -> list[str]:
    """Saves each ID that is new. Returns the ones that disagree with what is saved, unchanged."""
    saved = PersonExternalId.objects.filter(source=source).filter(
        Q(external_id__in=person_ids) | Q(person__in=set(person_ids.values()))
    )
    person_of, id_of = {}, {}
    for external_id, person_id in saved.values_list("external_id", "person_id"):
        person_of[external_id] = person_id
        id_of[person_id] = external_id

    new, conflicts = [], []
    for external_id, person_id in person_ids.items():
        if person_of.get(external_id) == person_id:
            continue
        if external_id in person_of or person_id in id_of:
            conflicts.append(external_id)
            continue
        id_of[person_id] = external_id
        new.append(PersonExternalId(person_id=person_id, source=source, external_id=external_id))
    PersonExternalId.objects.bulk_create(new, batch_size=BATCH)
    return conflicts


def _save_players(source: str, players: list[RosterPlayer], report: RosterReport) -> dict[str, int]:
    """Returns the person behind each MLB ID, adding anyone the register didn't have."""
    report.without_mlb_id = sorted({f"{p.name} ({p.source_id})" for p in players if not p.mlb_id})
    linked = [player for player in players if player.mlb_id]

    known = {
        row.external_id: row.person
        for row in PersonExternalId.objects.filter(
            source=MLB_ID, external_id__in={player.mlb_id for player in linked}
        ).select_related("person")
    }
    new = {
        player.mlb_id: Person(display_name=player.name, birth_date=player.birth_date)
        for player in linked
        if player.mlb_id not in known
    }
    _add_people(new)
    report.people_added = len(new)
    people = known | new

    names = {player.source_id: player.name for player in linked}
    conflicts = _add_external_ids(source, {p.source_id: people[p.mlb_id].pk for p in linked})
    report.id_conflicts = sorted(f"{names[source_id]} ({source_id})" for source_id in conflicts)

    # The MLB ID says who this is, so another spelling of the name is a confirmed one.
    spellings = {
        (people[player.mlb_id].pk, player.name)
        for player in linked
        if player.name != people[player.mlb_id].display_name
    }
    saved = PersonAlias.objects.filter(person__in={person for person, _ in spellings})
    PersonAlias.objects.bulk_create(
        [
            PersonAlias(person_id=person, alias=alias)
            for person, alias in sorted(spellings - set(saved.values_list("person_id", "alias")))
        ],
        batch_size=BATCH,
    )
    return {mlb_id: person.pk for mlb_id, person in people.items()}


def _save_teams(
    category: str, source: str, rosters: list[Roster], report: RosterReport
) -> dict[tuple[str, str], Team]:
    """Returns the team behind each of the source's team IDs and the name it had."""
    names = {roster.team_id: roster.franchise_name for roster in rosters}
    franchises = {
        row.external_id: row.franchise
        for row in FranchiseExternalId.objects.filter(source=source, external_id__in=names).select_related(
            "franchise"
        )
    }
    renamed = [f for team_id, f in franchises.items() if f.name != names[team_id]]
    for team_id, franchise in franchises.items():
        franchise.name = names[team_id]
    Franchise.objects.bulk_update(renamed, ["name"])

    category_id = Category.objects.values_list("pk", flat=True).get(code=category)
    new = {
        team_id: Franchise(category_id=category_id, name=name)
        for team_id, name in names.items()
        if team_id not in franchises
    }
    Franchise.objects.bulk_create(new.values())
    FranchiseExternalId.objects.bulk_create(
        [
            FranchiseExternalId(franchise=franchise, source=source, external_id=team_id)
            for team_id, franchise in new.items()
        ]
    )
    franchises |= new

    saved = {
        (team.franchise_id, team.name): team for team in Team.objects.filter(franchise__in=franchises.values())
    }
    teams, added = {}, []
    for roster in rosters:
        key = (franchises[roster.team_id].pk, roster.team_name)
        if key not in saved:
            saved[key] = Team(franchise_id=key[0], name=key[1], first_year=roster.season)
            added.append(saved[key])
        teams[roster.team_id, roster.team_name] = saved[key]
    Team.objects.bulk_create(added)
    report.teams_added = len(added)
    return teams


def _set_team_years(franchise_ids: set[int]) -> None:
    """A team's years are the seasons loaded so far. The name in use today has no last year."""
    changed = []
    teams = Team.objects.filter(franchise__in=franchise_ids).select_related("franchise")
    for team in teams.annotate(first=Min("personteamseason__season"), last=Max("personteamseason__season")):
        if team.first is None:
            continue
        years = (team.first, None if team.name == team.franchise.name else team.last)
        if years != (team.first_year, team.last_year):
            team.first_year, team.last_year = years
            changed.append(team)
    Team.objects.bulk_update(changed, ["first_year", "last_year"])
