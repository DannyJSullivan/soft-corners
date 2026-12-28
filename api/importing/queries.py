from dataclasses import dataclass

from importing.models import ImportBatch, ImportName, ImportRow
from importing.rules.sheet import Line, assemble


@dataclass(frozen=True)
class BatchSummary:
    lines: int
    sets: int
    cards: int
    combinations: int  # card and parallel combinations: the variants that publishing would make
    names: int
    problems: list[str]


def batch_summary(batch_id: int) -> BatchSummary:
    """What was saved for one import, counted from its rows."""
    rows = ImportRow.objects.filter(batch=batch_id).order_by("line_no")
    lines, problems = [], ImportBatch.objects.values_list("problems", flat=True).get(pk=batch_id)
    for number, raw, parsed, problem in rows.values_list("line_no", "raw", "parsed", "problem"):
        lines.append(Line(number, raw, parsed))
        if problem:
            problems += [f"line {number}: {text}" for text in problem.split("\n")]

    sets = assemble(lines).sets
    return BatchSummary(
        lines=len(lines),
        sets=len(sets),
        cards=sum(len(s.cards) for s in sets),
        combinations=sum(s.combinations for s in sets),
        names=ImportName.objects.filter(batch=batch_id).count(),
        problems=problems,
    )
