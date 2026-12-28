"""Saves set sheets to the import tables. Nothing here writes to the catalog."""

import hashlib
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict

from django.db import transaction

from catalog.models import SetKind
from importing.models import BatchStatus, Decision, ImportBatch, ImportName, ImportRow
from importing.queries import confirmed_names
from importing.rules.sheet import Problem, assemble, check, parse, read_lines
from people.models import Person
from people.queries import find_people, missing_rosters
from people.rules import pick
from people.services import add_spelling, remove_spelling


class SheetRefused(Exception):
    """The sheet was not saved. The message says why."""


class MatchRefused(Exception):
    """Nothing was matched or confirmed. The message says why."""


def save_sheet(
    text: str, source_name: str, source_text: str = "", page_problems: Iterable[Problem] = ()
) -> ImportBatch:
    """Saves a set sheet with everything that needs a look. A sheet with problems is saved too.

    `page_problems` are the ones found while building the sheet from a page.
    """
    lines = read_lines(text)
    sheet = assemble(lines)
    if not any(card_set.cards for card_set in sheet.sets):
        raise SheetRefused("There are no cards in this sheet.")

    by_line = defaultdict(list)
    for problem in [*page_problems, *check(lines, SetKind.values)]:
        by_line[problem.line].append(problem.text)

    with transaction.atomic():
        batch, is_new = ImportBatch.objects.get_or_create(
            sheet_sha256=hashlib.sha256(text.encode()).hexdigest(),
            defaults={
                "source_name": source_name,
                "source_url": sheet.header.get("source"),
                "source_text": source_text,
                "sheet": text,
                "problems": by_line.pop(None, []),
            },
        )
        if not is_new:
            raise SheetRefused(f"This sheet is already saved, as import {batch.pk}.")

        ImportRow.objects.bulk_create(
            ImportRow(
                batch=batch,
                line_no=line.number,
                raw=line.raw,
                parsed=line.parsed,
                problem="\n".join(by_line[line.number]) or None,
            )
            for line in lines
        )
        # In the order they are printed, and once each.
        names = dict.fromkeys(name for s in sheet.sets for card in s.cards for name in card.people)
        ImportName.objects.bulk_create(
            ImportName(batch=batch, printed_name=player, printed_team=team) for player, team in names
        )
    return batch


def match_names(batch_id: int) -> None:
    """Links every name that can only be one person, and saves who the others could be.

    Safe to repeat, such as after loading more rosters. It never changes what an admin decided.
    """
    with transaction.atomic():
        batch = _open_batch(batch_id)
        year = parse(batch.sheet).year
        if year is None:
            raise MatchRefused("The sheet's release line has no year.")
        if missing := missing_rosters(year):
            raise MatchRefused(f"Load the rosters for {' and '.join(map(str, missing))} first.")

        names = list(
            ImportName.objects.filter(batch=batch, decision__in=(Decision.PENDING, Decision.AUTO)).order_by("pk")
        )
        printed = {(name.printed_name, name.printed_team) for name in names}
        people, confirmed = find_people(printed, year), confirmed_names(printed)
        for name in names:
            candidates = people[name.printed_name, name.printed_team]
            name.candidates = [asdict(candidate) for candidate in candidates]
            name.person_id = pick(candidates, confirmed.get((name.printed_name, name.printed_team)))
            name.decision = Decision.AUTO if name.person_id else Decision.PENDING
        ImportName.objects.bulk_update(names, ["candidates", "person", "decision"], batch_size=1000)

        batch.status = BatchStatus.IN_REVIEW
        batch.save(update_fields=["status"])


def confirm_name(name_id: int, person_id: int) -> ImportName:
    """Saves who a printed name is, and the spelling, so neither is asked about again."""
    with transaction.atomic():
        name = ImportName.objects.select_for_update().filter(pk=name_id).first()
        if name is None:
            raise MatchRefused(f"There is no name {name_id}.")
        _open_batch(name.batch_id)
        person = Person.objects.filter(pk=person_id, merged_into=None).first()
        if person is None:
            raise MatchRefused(f"There is no person {person_id}.")

        before = name.person_id if name.decision == Decision.CONFIRMED else None
        name.person, name.decision = person, Decision.CONFIRMED
        name.save(update_fields=["person", "decision"])

        if before not in (None, person.pk):
            # The first choice was a mistake, so its spelling goes too, unless another name needs it.
            same = ImportName.objects.filter(
                printed_name=name.printed_name, person=before, decision=Decision.CONFIRMED
            )
            if not same.exists():
                remove_spelling(before, name.printed_name)
        add_spelling(person, name.printed_name)
    return name


def _open_batch(batch_id: int) -> ImportBatch:
    """The import, locked until the end of the transaction. One that is finished can't change."""
    batch = ImportBatch.objects.select_for_update().filter(pk=batch_id).first()
    if batch is None:
        raise MatchRefused(f"There is no import {batch_id}.")
    if batch.status in (BatchStatus.PUBLISHED, BatchStatus.DISCARDED):
        raise MatchRefused(f"Import {batch_id} is already {batch.status}.")
    return batch
