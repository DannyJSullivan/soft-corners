"""Takes a checklist from a pasted page to a published release. Only publish_import adds to the catalog."""

import hashlib
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import asdict, dataclass
from datetime import date

from django.db import transaction

from catalog.models import Release, SetKind
from catalog.ports import NewCard, NewParallel, NewPerson, NewRelease, NewSet
from catalog.services import add_release
from importing.models import BatchStatus, Decision, ImportBatch, ImportName, ImportRow, ImportTeam
from importing.queries import DECIDED, confirmed_names, confirmed_teams, publish_blockers
from importing.rules import page
from importing.rules.sheet import Sheet, assemble, check, parse, read_lines, render
from people.models import Category
from people.ports import ClubName
from people.queries import existing_people, find_people, find_teams, missing_rosters, people_by_mlb_id, team_names
from people.rules import pick
from people.services import (
    add_club_names,
    add_people,
    add_spellings,
    add_teams,
    remove_if_unused,
    remove_spellings,
)

UNDECIDED = (Decision.PENDING, Decision.AUTO)  # matching again leaves the others alone

BATCH = 1000
EARLIEST_YEAR = 1850  # before any club on a card, so an earlier year is a typing mistake


class ImportRefused(Exception):
    """Nothing was changed. The message says why, and `batch_id` is another import that is in the way."""

    def __init__(self, message: str, batch_id: int | None = None):
        super().__init__(message)
        self.batch_id = batch_id


@dataclass(frozen=True)
class OldName:
    """What an admin typed for a team that is an older name of a club we have."""

    club: str  # any other name the club has
    first_year: int | None  # None = left out, or not a year
    last_year: int | None


@dataclass(frozen=True)
class Answer:
    """What an admin picked for one printed name or team. Exactly one of these is set."""

    id: int | None = None  # a person or team we have
    typed: str = ""  # a player's MLB ID, or a team's name
    new: bool = False
    renamed: str = ""  # for a team that is new: the name of the team it was before
    old: OldName | None = None  # for a team that is new to us, but gone or renamed since


# --- the page and its sheet ------------------------------------------------------------


def save_page(text: str, source_name: str, category_id: int, source_url: str | None = None) -> ImportBatch:
    """Keeps a pasted page as it is, so every check can be repeated."""
    if "\0" in text:
        raise ImportRefused("This is not a text or HTML file.")
    if not any(section.cards for section in page.sections(page.page_lines(text))):
        raise ImportRefused("No card lines were found on this page. A card line looks like “1 Player - Team”.")
    return ImportBatch.objects.create(
        category_id=category_id,
        source_name=source_name,
        source_url=source_url or None,
        source_text=text,
        status=BatchStatus.PASTED,
    )


def label_page(batch_id: int, answer: str) -> None:
    """Makes the sheet from the page's own cards and what the AI said each section is.

    A second answer replaces the sheet, along with any changes made to it by hand.
    """
    with transaction.atomic():
        batch = _open_batch(batch_id)
        if not batch.source_text:
            raise ImportRefused("This import began as a set sheet, so it has no page to label.")
        try:
            labels = page.read_answer(answer)
        except page.AnswerError as error:
            raise ImportRefused(str(error)) from None
        batch.label_answer = answer
        found = page.sections(page.page_lines(batch.source_text))
        _save_sheet(batch, render(page.build(found, labels, batch.source_url or "")))


def replace_sheet(batch_id: int, text: str) -> None:
    """Saves a sheet corrected by hand and checks it again. Decisions stay for names that are still in it."""
    with transaction.atomic():
        _save_sheet(_open_batch(batch_id), text)


def save_sheet(text: str, source_name: str, category: str = "baseball") -> ImportBatch:
    """Starts an import from a set sheet, for a checklist that isn't a web page."""
    with transaction.atomic():
        batch = ImportBatch(source_name=source_name, category=Category.objects.get(code=category))
        _save_sheet(batch, text)
    return batch


def _save_sheet(batch: ImportBatch, text: str) -> None:
    """Saves a sheet with everything that needs a look. A sheet with problems is saved too."""
    text = text.replace("\r\n", "\n")  # what a browser's text box sends
    lines = read_lines(text)
    sheet = assemble(lines)
    if not any(card_set.cards for card_set in sheet.sets):
        raise ImportRefused("There are no cards in this sheet.")
    sha256 = hashlib.sha256(text.encode()).hexdigest()
    same = ImportBatch.objects.filter(sheet_sha256=sha256).exclude(status=BatchStatus.DISCARDED)
    if saved := same.exclude(pk=batch.pk).first():
        advice = "" if saved.is_finished else " To use this one, discard that one first, then save this again."
        raise ImportRefused(f"This sheet is already saved, as import {saved.pk}.{advice}", saved.pk)

    problems = check(lines, SetKind.values)
    if batch.label_answer:
        found = page.sections(page.page_lines(batch.source_text))
        problems = [*page.compare(found, page.read_answer(batch.label_answer), sheet), *problems]
    by_line = defaultdict(list)
    for problem in problems:
        by_line[problem.line].append(problem.text)

    batch.sheet, batch.sheet_sha256 = text, sha256
    batch.source_url = sheet.header.get("source") or batch.source_url
    batch.problems = by_line.pop(None, [])
    batch.status = BatchStatus.PARSED
    batch.save()

    ImportRow.objects.filter(batch=batch).delete()
    ImportRow.objects.bulk_create(
        [
            ImportRow(
                batch=batch,
                line_no=line.number,
                raw=line.raw,
                parsed=line.parsed,
                problem="\n".join(by_line[line.number]) or None,
            )
            for line in lines
        ],
        batch_size=BATCH,
    )
    _save_printed_names(batch, sheet)


def _save_printed_names(batch: ImportBatch, sheet: Sheet) -> None:
    """One row for each name and team in the sheet. The ones that were there before keep their decisions."""
    names = dict.fromkeys(sheet.names)
    saved = {
        (name, team): pk
        for pk, name, team in ImportName.objects.filter(batch=batch).values_list("pk", "printed_name", "printed_team")
    }
    ImportName.objects.filter(pk__in=[pk for name, pk in saved.items() if name not in names]).delete()
    ImportName.objects.bulk_create(
        [ImportName(batch=batch, printed_name=n, printed_team=t) for n, t in names if (n, t) not in saved],
        batch_size=BATCH,
    )
    ImportTeam.objects.filter(batch=batch).exclude(printed_team__in=sheet.teams).delete()


# --- names and teams -------------------------------------------------------------------


def match_names(batch_id: int) -> None:
    """Links every team and name that can only be one, and saves who the others could be.

    Safe to repeat, such as after loading more rosters. It never changes what an admin decided.
    """
    with transaction.atomic():
        _match(_open_batch(batch_id))


def save_answers(batch_id: int, names: dict[int, Answer], teams: dict[int, Answer]) -> int:
    """Saves an admin's answers by the id of each printed name and team, then matches the rest again.

    Returns how many answers were new. If one can't be used, none are saved.
    """
    with transaction.atomic():
        batch = _open_batch(batch_id)
        saved = _confirm_teams(batch, teams) + _confirm_names(batch, names)
        if saved:
            # A team settles who some of its players are, and a new person can be a choice elsewhere.
            _match(batch)
    return saved


def confirm_name(name_id: int, person_id: int) -> ImportName:
    """Saves who a printed name is, and the spelling, so neither is asked about again."""
    with transaction.atomic():
        name = ImportName.objects.filter(pk=name_id).first()
        if name is None:
            raise ImportRefused(f"There is no name {name_id}.")
        _confirm_names(_open_batch(name.batch_id), {name_id: Answer(id=person_id)})
        name.refresh_from_db()
    return name


def _match(batch: ImportBatch) -> None:
    year = _year(batch)
    if missing := missing_rosters(year):
        raise ImportRefused(f"Load the rosters for {' and '.join(map(str, missing))} first.")
    _match_teams(batch, parse(batch.sheet).teams, year)
    decided = ImportTeam.objects.filter(batch=batch, team__isnull=False)
    team_ids = dict(decided.values_list("printed_team", "team_id"))

    names = list(ImportName.objects.filter(batch=batch, decision__in=UNDECIDED).order_by("pk"))
    printed = {(name.printed_name, name.printed_team) for name in names}
    people, confirmed = find_people(printed, year, team_ids), confirmed_names(printed)
    for name in names:
        candidates = people[name.printed_name, name.printed_team]
        name.candidates = [asdict(candidate) for candidate in candidates]
        name.person_id = pick(candidates, confirmed.get((name.printed_name, name.printed_team)))
        name.decision = Decision.AUTO if name.person_id else Decision.PENDING
    ImportName.objects.bulk_update(names, ["candidates", "person", "decision"], batch_size=BATCH)

    batch.status = BatchStatus.IN_REVIEW
    batch.save(update_fields=["status"])


def _match_teams(batch: ImportBatch, printed: list[str], year: int) -> None:
    saved = set(ImportTeam.objects.filter(batch=batch).values_list("printed_team", flat=True))
    ImportTeam.objects.bulk_create(
        [ImportTeam(batch=batch, printed_team=team) for team in printed if team not in saved]
    )
    teams = list(ImportTeam.objects.filter(batch=batch, decision__in=UNDECIDED).order_by("pk"))
    names = {team.printed_team for team in teams}
    matches = find_teams(names, batch.category_id, year)
    confirmed = confirmed_teams(names, batch.category_id)
    for team in teams:
        match = matches[team.printed_team]
        team.candidates = match.candidates
        team.team_id = confirmed.get(team.printed_team) or match.team_id
        team.decision = Decision.AUTO if team.team_id else Decision.PENDING
    ImportTeam.objects.bulk_update(teams, ["candidates", "team", "decision"], batch_size=BATCH)


def _confirm_names(batch: ImportBatch, answers: dict[int, Answer]) -> int:
    rows = _rows(ImportName, batch, answers)
    by_mlb_id = people_by_mlb_id({answer.typed for answer in answers.values() if answer.typed})
    people = existing_people({answer.id for answer in answers.values() if answer.id})
    new = add_people([row.printed_name for row in rows if answers[row.pk].new])

    changed, problems = {}, []  # changed: each row with who it was before
    for row in rows:
        answer = answers[row.pk]
        if answer.new:
            person = new[row.printed_name]
        elif answer.typed:
            person = by_mlb_id.get(answer.typed)
            if person is None:
                problems.append(f"{row.printed_name}: there is no player with MLB ID {answer.typed}.")
        else:
            person = answer.id if answer.id in people else None
            if person is None:
                problems.append(f"{row.printed_name}: there is no person {answer.id}.")
        if person != row.person_id or row.decision in UNDECIDED:
            changed[row] = (row.person_id, row.decision)
            row.person_id, row.decision = person, Decision.CREATED if answer.new else Decision.CONFIRMED
    if problems:
        raise ImportRefused(" ".join(problems))
    ImportName.objects.bulk_update(changed, ["person", "decision"], batch_size=BATCH)

    # If the first choice was a mistake, its spelling goes too, unless another name needs it.
    before = {
        (person, row.printed_name)
        for row, (person, decision) in changed.items()
        if decision in DECIDED and person != row.person_id
    }
    if before:
        needed = ImportName.objects.filter(person__in={person for person, _ in before}, decision__in=DECIDED)
        remove_spellings(before - set(needed.values_list("person_id", "printed_name")))
        remove_if_unused(people={person for person, _ in before})
    add_spellings([(row.person_id, row.printed_name) for row in changed])
    return len(changed)


def _confirm_teams(batch: ImportBatch, answers: dict[int, Answer]) -> int:
    rows = _rows(ImportTeam, batch, answers)
    if not rows:
        return 0
    known = team_names(batch.category_id)
    by_name = defaultdict(list)
    for team, name in known.items():
        by_name[name].append(team)
    new = add_teams(
        batch.category_id, [row.printed_team for row in rows if answers[row.pk].new], _year(batch)
    )

    problems, named = [], {}  # named: the team that was typed for each row
    club_names = {}
    for row in rows:
        answer = answers[row.pk]
        if name := answer.typed or answer.renamed or (answer.old.club if answer.old else ""):
            same = by_name[name]
            named[row.pk] = same[0] if len(same) == 1 else None
            if len(same) != 1:
                problems.append(f"{row.printed_team}: {len(same) or 'no'} teams are called “{name}”.")
        if answer.old and (wrong := _wrong_in_old_name(answer.old, _year(batch))):
            problems.append(f"{row.printed_team}: {wrong}.")
        elif answer.old and named[row.pk]:
            club_names[row.printed_team] = ClubName(named[row.pk], answer.old.first_year, answer.old.last_year)
        elif answer.renamed and named[row.pk]:
            club_names[row.printed_team] = ClubName(named[row.pk], _year(batch))
    new |= add_club_names(club_names)

    changed, before = [], set()
    for row in rows:
        answer = answers[row.pk]
        created = answer.new or answer.renamed or answer.old
        if created:
            team = new.get(row.printed_team)
        elif answer.typed:
            team = named[row.pk]
        else:
            team = answer.id if answer.id in known else None
            if team is None:
                problems.append(f"{row.printed_team}: there is no team {answer.id}.")
        if team != row.team_id or row.decision in UNDECIDED:
            if row.decision in DECIDED:
                before.add(row.team_id)
            row.team_id, row.decision = team, Decision.CREATED if created else Decision.CONFIRMED
            changed.append(row)
    if problems:
        raise ImportRefused(" ".join(problems))
    ImportTeam.objects.bulk_update(changed, ["team", "decision"], batch_size=BATCH)
    if before:
        remove_if_unused(teams=before)
    return len(changed)


def _wrong_in_old_name(old: OldName, year: int) -> str | None:
    """Why an old name can't be saved for a release from this year."""
    if not old.club:
        return "type another name of the club"
    if not (old.first_year and old.last_year):
        return "type the first and last year it had this name, such as 1932 and 1957"
    if not EARLIEST_YEAR <= old.first_year <= old.last_year <= year:
        return f"the years have to run from the first to the last, between {EARLIEST_YEAR} and {year}"
    return None


def _rows(model, batch: ImportBatch, answers: Collection[int]) -> list:
    rows = list(model.objects.filter(batch=batch, pk__in=answers).order_by("pk"))
    if len(rows) != len(answers):
        raise ImportRefused("The import changed after you opened this page. Look at it again.")
    return rows


# --- publishing ------------------------------------------------------------------------


def publish_import(batch_id: int, maker: str, brand: str, released_on: date | None = None) -> Release:
    """Adds the release, its cards and their variants to the catalog. If anything fails, nothing is saved."""
    with transaction.atomic():
        batch = _open_batch(batch_id)
        if blockers := publish_blockers(batch_id):
            raise ImportRefused(" ".join(blockers))
        sheet = parse(batch.sheet)
        release, cards = add_release(
            NewRelease(
                category_id=batch.category_id,
                maker=maker,
                brand=brand,
                name=sheet.release,
                year=sheet.year,
                season_label=sheet.season_label,
                released_on=released_on,
                sets=tuple(_new_sets(batch, sheet)),
            )
        )
        lines = {card.line: cards[s.name, card.number].pk for s in sheet.sets for card in s.cards}
        _point_rows_at_cards(batch, lines)
        batch.release, batch.status = release, BatchStatus.PUBLISHED
        batch.save(update_fields=["release", "status"])
    return release


def _new_sets(batch: ImportBatch, sheet: Sheet) -> Iterable[NewSet]:
    names = ImportName.objects.filter(batch=batch).values_list("printed_name", "printed_team", "person_id")
    people = {(name, team): person for name, team, person in names}
    teams = dict(ImportTeam.objects.filter(batch=batch).values_list("printed_team", "team_id"))
    for s in sheet.sets:
        yield NewSet(
            name=s.name,
            kind=s.kind,
            print_run=s.run,
            parallels=tuple(
                NewParallel(
                    p.name,
                    p.run,
                    frozenset(card.number for card in s.cards if p.applies_to(card.number)),
                    tuple(p.found_in),
                )
                for p in s.parallels
            ),
            cards=tuple(
                NewCard(
                    card.number,
                    card.rookie,
                    tuple(card.marks),
                    tuple(
                        NewPerson(people[name, team], name, teams[team] if team else None)
                        for name, team in card.people
                    ),
                    card.title,
                    None if card.people or not card.team else teams[card.team],
                )
                for card in s.cards
            ),
            varies=s.varies,
        )


def _point_rows_at_cards(batch: ImportBatch, cards: dict[int, int]) -> None:
    """Each card's line, and the lines of the other players on it, point at the card."""
    card, rows = None, []
    for row in ImportRow.objects.filter(batch=batch).order_by("line_no").only("line_no", "parsed"):
        card = cards.get(row.line_no, card)
        if row.parsed["type"] in ("card", "person"):
            row.card_id = card
            rows.append(row)
    ImportRow.objects.bulk_update(rows, ["card"], batch_size=BATCH)


def discard_import(batch_id: int) -> None:
    """Gives up on an import. Its rows stay, and so do the answers it holds for later sheets."""
    with transaction.atomic():
        batch = _open_batch(batch_id)
        batch.status = BatchStatus.DISCARDED
        batch.save(update_fields=["status"])


def _open_batch(batch_id: int) -> ImportBatch:
    """The import, locked until the end of the transaction. One that is finished can't change."""
    batches = ImportBatch.objects.select_for_update().defer("source_text", "label_answer")
    batch = batches.filter(pk=batch_id).first()
    if batch is None:
        raise ImportRefused(f"There is no import {batch_id}.")
    if batch.is_finished:
        raise ImportRefused(f"Import {batch_id} is already {batch.status}.")
    return batch


def _year(batch: ImportBatch) -> int:
    year = parse(batch.sheet).year
    if year is None:
        raise ImportRefused("The sheet's release line has no year.")
    return year
