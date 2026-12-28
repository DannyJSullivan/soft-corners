import random
from collections.abc import Collection
from dataclasses import dataclass

from importing.models import Decision, ImportBatch, ImportName, ImportRow
from importing.rules.sheet import Line, assemble
from people.queries import PersonSummary, normed, person_summaries
from people.rules import Confirmed, Evidence, squash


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


@dataclass(frozen=True)
class NameCounts:
    linked: int
    confirmed: int
    review: int
    not_found: int


@dataclass(frozen=True)
class Choice:
    person: PersonSummary
    evidence: Evidence


@dataclass(frozen=True)
class PendingName:
    """A name an admin has to decide. The choices are best first, and can be empty."""

    id: int
    printed_name: str
    printed_team: str
    choices: list[Choice]

    @property
    def evidence(self) -> Evidence | None:
        """What the best choice has going for it. None = nobody has the name or one like it."""
        return self.choices[0].evidence if self.choices else None

    @property
    def found(self) -> bool:
        return _found([choice.evidence for choice in self.choices])


@dataclass(frozen=True)
class Link:
    """A name that was linked without asking."""

    id: int
    printed_name: str
    printed_team: str
    person: PersonSummary


def _found(evidence: Collection[str]) -> bool:
    """Whether anybody has the name. Someone with a similar one is only a suggestion."""
    return any(kind != Evidence.SIMILAR for kind in evidence)


def name_counts(batch_id: int) -> NameCounts:
    rows = ImportName.objects.filter(batch=batch_id).values_list("decision", "candidates")
    pending = [candidates for decision, candidates in rows if decision == Decision.PENDING]
    review = sum(_found([c["evidence"] for c in candidates]) for candidates in pending)
    decisions = [decision for decision, _ in rows]
    return NameCounts(
        linked=decisions.count(Decision.AUTO),
        confirmed=decisions.count(Decision.CONFIRMED) + decisions.count(Decision.CREATED),
        review=review,
        not_found=len(pending) - review,
    )


def pending_names(batch_id: int) -> list[PendingName]:
    """Every name that still needs a decision, in the order of the sheet."""
    names = list(ImportName.objects.filter(batch=batch_id, decision=Decision.PENDING).order_by("pk"))
    people = person_summaries({c["person_id"] for name in names for c in name.candidates})
    return [
        PendingName(
            name.pk,
            name.printed_name,
            name.printed_team,
            [Choice(people[c["person_id"]], Evidence(c["evidence"])) for c in name.candidates],
        )
        for name in names
    ]


def links_to_check(batch_id: int, count: int) -> list[Link]:
    """Automatic links to check by hand: the riskiest first, then a random choice of the rest.

    A link is riskier when someone else has the name, or the team is written differently here. The
    same import always gives the same list, so a check can be stopped and picked up again.
    """
    names = list(ImportName.objects.filter(batch=batch_id, decision=Decision.AUTO).order_by("pk"))
    people = person_summaries({name.person_id for name in names})

    def is_risky(name: ImportName) -> bool:
        teams = {team for team, _ in people[name.person_id].teams}
        return len(name.candidates) > 1 or name.printed_team not in teams

    chosen = [name for name in names if is_risky(name)][:count]
    rest = [name for name in names if not is_risky(name)]
    chosen += random.Random(batch_id).sample(rest, min(count - len(chosen), len(rest)))
    return [Link(n.pk, n.printed_name, n.printed_team, people[n.person_id]) for n in chosen]


def confirmed_names(printed: Collection[tuple[str, str]]) -> dict[tuple[str, str], Confirmed]:
    """What an admin last decided for the same names and teams, on any sheet."""
    rows = list(
        ImportName.objects.filter(decision__in=(Decision.CONFIRMED, Decision.CREATED))
        .order_by("pk")
        .values_list("printed_name", "printed_team", "person_id", "candidates")
    )
    if not rows:
        return {}
    pairs = [*printed, *((name, team) for name, team, *_ in rows)]
    plain = {text: squash(name) for text, name in normed([text for pair in pairs for text in pair]).items()}
    decided = {
        (plain[name], plain[team]): Confirmed(person, frozenset(c["person_id"] for c in candidates))
        for name, team, person, candidates in rows
    }
    found = {(name, team): decided.get((plain[name], plain[team])) for name, team in printed}
    return {pair: confirmed for pair, confirmed in found.items() if confirmed}
