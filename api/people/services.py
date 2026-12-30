"""Loads people and rosters, and saves what an admin adds. Loading the same data again adds nothing."""

from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Exists, Max, Min, OuterRef, ProtectedError, Q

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
from people.ports import RETROSHEET_ID, Club, ClubName, RegisterPerson, Roster, RosterPlayer
from people.queries import MLB_ID, normed
from people.rules import squash
from shared.errors import Refused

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
    """Adds new people, and brings birth dates and years up to date. Names are never overwritten.

    Someone without an MLB ID is found by their Retrosheet ID, and stays the same person when the register
    gives them an MLB ID later.
    """
    entries = list({entry.mlb_id or (RETROSHEET_ID, entry.retrosheet_id): entry for entry in entries}.values())

    with transaction.atomic():
        by_mlb_id = _people_by_mlb_id(entries)
        known = by_mlb_id | _people_by_retrosheet_id([entry for entry in entries if entry not in by_mlb_id])
        changed = [person for entry, person in known.items() if _bring_up_to_date(person, entry)]
        Person.objects.bulk_update(changed, ["birth_date", "first_year", "last_year"], batch_size=BATCH)

        new = {
            entry: Person(
                display_name=entry.name,
                birth_date=entry.birth_date,
                first_year=entry.first_year,
                last_year=entry.last_year,
            )
            for entry in entries
            if entry not in known
        }
        Person.objects.bulk_create(new.values(), batch_size=BATCH)

        people = known | new
        _add_external_ids(
            MLB_ID,
            {
                entry.mlb_id: person.pk
                for entry, person in people.items()
                if entry.mlb_id and entry not in by_mlb_id
            },
        )
        _add_external_ids(
            RETROSHEET_ID,
            {entry.retrosheet_id: person.pk for entry, person in people.items() if entry.retrosheet_id},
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


def link_players(source: str, players: Collection[RosterPlayer]) -> dict[str, int]:
    """The person behind each of a source's player IDs, by the MLB ID alone. Leaves out players without one."""
    with transaction.atomic():
        people = _save_players(source, list(players), RosterReport())
    return {player.source_id: people[player.mlb_id] for player in players if player.mlb_id}


def add_spellings(spellings: Collection[tuple[int, str]]) -> None:
    """Saves other ways to write people's names, unless they only differ in punctuation."""
    people = {person for person, _ in spellings}
    known = [
        *Person.objects.filter(pk__in=people).values_list("pk", "display_name"),
        *PersonAlias.objects.filter(person__in=people).values_list("person_id", "alias"),
    ]
    plain = {text: squash(name) for text, name in normed([text for _, text in [*spellings, *known]]).items()}
    seen, new = {(person, plain[name]) for person, name in known}, []
    for person, spelling in spellings:
        if (person, plain[spelling]) not in seen:
            seen.add((person, plain[spelling]))
            new.append(PersonAlias(person_id=person, alias=spelling))
    PersonAlias.objects.bulk_create(new)


def remove_spellings(spellings: Collection[tuple[int, str]]) -> None:
    """For spellings saved by mistake. If a roster uses one too, load_rosters adds it again."""
    aliases = PersonAlias.objects.filter(person__in={person for person, _ in spellings})
    wrong = [pk for pk, *alias in aliases.values_list("pk", "person_id", "alias") if tuple(alias) in spellings]
    PersonAlias.objects.filter(pk__in=wrong).delete()


def add_people(names: Collection[str]) -> dict[str, int]:
    """Adds people that no source has. Spellings of one name are one new person."""
    plain = {text: squash(name) for text, name in normed(names).items()}
    new = {}
    for name in names:
        new.setdefault(plain[name], Person(display_name=name))
    Person.objects.bulk_create(new.values())
    return {name: new[plain[name]].pk for name in names}


def add_teams(category_id: int, names: Collection[str], year: int) -> dict[str, int]:
    """Adds teams that no source has, such as rookie league ones, as they were named in this year."""
    plain = {text: squash(name) for text, name in normed(names).items()}
    first = {}
    for name in names:
        first.setdefault(plain[name], name)
    saved = Franchise.objects.filter(category=category_id, name__in=first.values())
    franchises = {franchise.name: franchise for franchise in saved}
    new = [Franchise(category_id=category_id, name=name) for name in first.values() if name not in franchises]
    Franchise.objects.bulk_create(new)
    franchises |= {franchise.name: franchise for franchise in new}
    teams = {key: Team(franchise=franchises[name], name=name, first_year=year) for key, name in first.items()}
    Team.objects.bulk_create(teams.values())
    return {name: teams[plain[name]].pk for name in names}


def add_club_names(names: dict[str, ClubName]) -> dict[str, int]:
    """Adds other names of clubs we have, older or newer. Returns the team of each name.

    A club that already has the name keeps that team. An old name's years are corrected, unless rosters
    use the team, because load_rosters sets its years then. If a source has the name too, load_rosters
    uses the same team.
    """
    if not names:
        return {}
    clubs = dict(
        Team.objects.filter(pk__in={club.team_id for club in names.values()}).values_list("pk", "franchise")
    )
    on_roster = Exists(PersonTeamSeason.objects.filter(team=OuterRef("pk")))
    saved = list(Team.objects.filter(franchise__in=clubs.values()).annotate(on_roster=on_roster).order_by("-pk"))
    plain = {text: squash(name) for text, name in normed([*names, *(team.name for team in saved)]).items()}
    teams = {(team.franchise_id, plain[team.name]): team for team in saved}
    new, changed = [], []
    for name, club in names.items():
        key, years = (clubs[club.team_id], plain[name]), (club.first_year, club.last_year)
        team = teams.get(key)
        if team is None:
            teams[key] = Team(franchise_id=key[0], name=name, first_year=years[0], last_year=years[1])
            new.append(teams[key])
        elif team.pk and club.last_year and not team.on_roster and years != (team.first_year, team.last_year):
            team.first_year, team.last_year = years
            changed.append(team)
    Team.objects.bulk_create(new)
    Team.objects.bulk_update(changed, ["first_year", "last_year"])
    return {name: teams[clubs[club.team_id], plain[name]].pk for name, club in names.items()}


def load_clubs(category: str, clubs: Collection[Club]) -> dict[str, int]:
    """Adds clubs and the names they had, and returns the team of each name. It never changes a team that is
    there, because rosters and admins decide its years.

    A club is found by any of its IDs. Without one, it can only be a club that an admin added under one of
    these names, which no source has an ID for.
    """
    with transaction.atomic():
        category_id = Category.objects.values_list("pk", flat=True).get(code=category)
        franchises = _find_clubs(category_id, clubs)
        new = [
            Franchise(category_id=category_id, name=club.names[-1].name)
            for club, franchise in zip(clubs, franchises, strict=True)
            if franchise is None
        ]
        Franchise.objects.bulk_create(new)
        added = iter(new)
        owners = [franchise or next(added).pk for franchise in franchises]

        ids = {
            (source, external_id): owner
            for club, owner in zip(clubs, owners, strict=True)
            for source, external_ids in club.ids.items()
            for external_id in external_ids
        }
        saved = _club_ids(ids)
        FranchiseExternalId.objects.bulk_create(
            [
                FranchiseExternalId(franchise_id=owner, source=source, external_id=external_id)
                for (source, external_id), owner in ids.items()
                if (source, external_id) not in saved
            ]
        )
        return _save_club_names(clubs, owners)


def remove_if_unused(people: Collection[int] = (), teams: Collection[int] = ()) -> None:
    """Takes back what add_people, add_teams and add_club_names added by mistake. It leaves anything that
    is in use, and anything a source has an ID for."""
    known = PersonExternalId.objects.filter(person=OuterRef("pk"))
    for person in Person.objects.filter(~Exists(known), pk__in=people):
        _delete_if_unused(person)
    known = FranchiseExternalId.objects.filter(franchise=OuterRef("franchise"))
    other_name = Team.objects.filter(franchise=OuterRef("franchise")).exclude(pk=OuterRef("pk"))
    # A source's own team is in use by its rosters.
    removable = Team.objects.filter(~Exists(known) | Exists(other_name), pk__in=teams)
    for team in removable.select_related("franchise"):
        if _delete_if_unused(team):
            _delete_if_unused(team.franchise)


def _delete_if_unused(row: Person | Team | Franchise) -> bool:
    try:
        with transaction.atomic():
            row.delete()
    except ProtectedError:
        return False
    return True


def _people_by_mlb_id(entries: Collection[RegisterPerson]) -> dict[RegisterPerson, Person]:
    rows = PersonExternalId.objects.filter(source=MLB_ID).select_related("person")
    people = {row.external_id: row.person for row in rows}
    return {entry: people[entry.mlb_id] for entry in entries if entry.mlb_id in people}


def _people_by_retrosheet_id(entries: Collection[RegisterPerson]) -> dict[RegisterPerson, Person]:
    by_id = {entry.retrosheet_id: entry for entry in entries if entry.retrosheet_id}
    has_mlb_id = Exists(PersonExternalId.objects.filter(source=MLB_ID, person=OuterRef("person")))
    rows = PersonExternalId.objects.filter(source=RETROSHEET_ID, external_id__in=by_id)
    return {
        by_id[row.external_id]: row.person
        for row in rows.annotate(has_mlb_id=has_mlb_id).select_related("person")
        # Two MLB IDs are two people, whatever the Retrosheet ID says.
        if not (by_id[row.external_id].mlb_id and row.has_mlb_id)
    }


def _club_ids(ids: Collection[tuple[str, str]]) -> dict[tuple[str, str], int]:
    """The club behind each source and ID that is saved."""
    rows = FranchiseExternalId.objects.filter(
        source__in={source for source, _ in ids}, external_id__in={external_id for _, external_id in ids}
    )
    return {(source, i): pk for source, i, pk in rows.values_list("source", "external_id", "franchise")}


def _find_clubs(category_id: int, clubs: Collection[Club]) -> list[int | None]:
    """The franchise of each club, or None when it is new."""
    ids = [{(source, i) for source, external_ids in club.ids.items() for i in external_ids} for club in clubs]
    saved = _club_ids(set().union(*ids))
    has_id = Exists(FranchiseExternalId.objects.filter(franchise=OuterRef("franchise")))
    teams = Team.objects.filter(~has_id, franchise__category=category_id).values_list("name", "franchise")
    plain = normed([*(name for name, _ in teams), *(years.name for club in clubs for years in club.names)])
    by_name = defaultdict(set)
    for name, franchise in teams:
        by_name[squash(plain[name])].add(franchise)

    found = []
    for club, club_ids in zip(clubs, ids, strict=True):
        franchises = {saved[key] for key in club_ids if key in saved}
        if not franchises:
            franchises = set().union(*(by_name[squash(plain[years.name])] for years in club.names))
        if len(franchises) > 1:
            raise Refused(f"{club.names[-1].name} is more than one club in the database: {sorted(franchises)}.")
        found.append(next(iter(franchises), None))
    return found


def _save_club_names(clubs: Collection[Club], owners: Collection[int]) -> dict[str, int]:
    saved = list(Team.objects.filter(franchise__in=owners).order_by("-pk").values_list("franchise", "name", "pk"))
    names = [years.name for club in clubs for years in club.names]
    plain = {text: squash(name) for text, name in normed([*names, *(name for _, name, _ in saved)]).items()}
    known = {(franchise, plain[name]): pk for franchise, name, pk in saved}

    new = {}
    for club, owner in zip(clubs, owners, strict=True):
        for years in club.names:
            key = (owner, plain[years.name])
            if key in new:  # the name came back
                new[key].last_year = years.last_year
            elif key not in known:
                new[key] = Team(
                    franchise_id=owner, name=years.name, first_year=years.first_year, last_year=years.last_year
                )
    Team.objects.bulk_create(new.values())
    known |= {key: team.pk for key, team in new.items()}
    return {
        years.name: known[owner, plain[years.name]]
        for club, owner in zip(clubs, owners, strict=True)
        for years in club.names
    }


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
