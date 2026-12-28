"""Saves set sheets to the import tables. Nothing here writes to the catalog."""

import hashlib
from collections import defaultdict
from collections.abc import Iterable

from django.db import transaction

from catalog.models import SetKind
from importing.models import ImportBatch, ImportName, ImportRow
from importing.rules.sheet import Problem, assemble, check, read_lines


class SheetRefused(Exception):
    """The sheet was not saved. The message says why."""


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
