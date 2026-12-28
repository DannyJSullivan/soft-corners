import random
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass

from django.db.models import Count, F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce, Left

from catalog.models import SetKind
from catalog.queries import has_release
from importing.models import BatchStatus, Decision, ImportBatch, ImportName, ImportRow, ImportTeam
from importing.rules import page
from importing.rules.sheet import CardSet, Line, Problem, Sheet, assemble, must_fix, name_and_team, parse
from people.queries import PersonSummary, normed, person_summaries, team_names
from people.rules import Candidate, Confirmed, Evidence, is_likely, squash, suggest

WHY = {
    Evidence.TEAM: "More than one person fits, or someone new does since you last decided",
    Evidence.OTHER_TEAM: "The name is known, but nobody with it was on that team in those seasons",
    Evidence.NO_ROSTER: "The name is known, but there is no roster for a team with that name",
    Evidence.SUFFIX: "Only a suffix such as Jr. differs",
    Evidence.SIMILAR: "Not found. These people on that team have a similar name",
    None: "Not found",
}
WHY_WITHOUT_TEAM = "The name is known, but the card shows no team to check it against"

DECIDED = (Decision.CONFIRMED, Decision.CREATED)


def import_list() -> QuerySet[ImportBatch]:
    """Every import, without the long texts. `sheet_start` is enough to read the release's name from."""
    texts = ("source_text", "label_answer", "sheet", "problems")
    return ImportBatch.objects.defer(*texts).annotate(
        sheet_start=Left("sheet", 300),
        has_page=~Q(source_text=""),
        teams_left=_pending(ImportTeam),
        names_left=_pending(ImportName),
        to_decide=F("teams_left") + F("names_left"),
    )


def _pending(model) -> Coalesce:
    rows = model.objects.filter(batch=OuterRef("pk"), decision=Decision.PENDING).order_by().values("batch")
    return Coalesce(Subquery(rows.annotate(count=Count("pk")).values("count")), 0)


def import_name(batch: ImportBatch) -> str:
    """The release's name, or where the page is from until it is labeled. `batch` is from import_list."""
    return parse(batch.sheet_start).release or batch.source_name


def next_step(batch: ImportBatch) -> str:
    """The page an import waits on. A finished one only has its sheet to look at."""
    if batch.status == BatchStatus.IN_REVIEW:
        return "review" if batch.to_decide else "publish"
    return "label" if batch.status == BatchStatus.PASTED else "check"


def sheet_text(batch_id: int) -> str:
    return ImportBatch.objects.values_list("sheet", flat=True).get(pk=batch_id)


@dataclass(frozen=True)
class BatchSummary:
    lines: int
    release: str
    sets: list[CardSet]
    names: int  # each name and team once
    must_fix: list[Problem]  # publishing waits for these
    to_check: list[Problem]  # these are only worth a look

    @property
    def cards(self) -> int:
        return sum(len(s.cards) for s in self.sets)

    @property
    def combinations(self) -> int:
        """Card and parallel combinations: the variants that publishing would make."""
        return sum(s.combinations for s in self.sets)

    @property
    def stated_cards(self) -> int:
        return sum(s.stated_count or 0 for s in self.sets)

    @property
    def counts_match(self) -> bool:
        return all(s.stated_count in (None, len(s.cards)) for s in self.sets)

    @property
    def people(self) -> int:
        return len({name for s in self.sets for card in s.cards for name, _ in card.people})

    @property
    def teams(self) -> int:
        return len(Sheet(sets=self.sets).teams)

    @property
    def problems(self) -> list[Problem]:
        return self.must_fix + self.to_check


def batch_summary(batch_id: int) -> BatchSummary:
    """What was saved for one import, counted from its rows."""
    rows = ImportRow.objects.filter(batch=batch_id).order_by("line_no")
    texts = ImportBatch.objects.values_list("problems", flat=True).get(pk=batch_id)
    lines, problems = [], [Problem(text) for text in texts]
    for number, raw, parsed, problem in rows.values_list("line_no", "raw", "parsed", "problem"):
        lines.append(Line(number, raw, parsed))
        if problem:
            problems += [Problem(text, number) for text in problem.split("\n")]

    sheet, fix = assemble(lines), must_fix(lines, SetKind.values)
    return BatchSummary(
        lines=len(lines),
        release=sheet.release,
        sets=sheet.sets,
        names=ImportName.objects.filter(batch=batch_id).count(),
        must_fix=fix,
        to_check=[problem for problem in problems if problem not in fix],
    )


def label_prompt(batch_id: int) -> str:
    """What to paste into any AI. "" = the import began as a set sheet, so there is no page to label."""
    text = ImportBatch.objects.values_list("source_text", flat=True).get(pk=batch_id)
    return page.prompt(page.sections(page.page_lines(text)), SetKind.values) if text else ""


def page_notes(batch_id: int) -> dict[str, list[str]]:
    """What the page itself says about each set, to read beside what the sheet says."""
    text, answer = ImportBatch.objects.values_list("source_text", "label_answer").get(pk=batch_id)
    if not (text and answer):
        return {}
    return page.notes_by_set(page.sections(page.page_lines(text)), page.read_answer(answer))


def publish_blockers(batch_id: int) -> list[str]:
    """Everything that has to be done before this import can be published."""
    if ImportBatch.objects.values_list("status", flat=True).get(pk=batch_id) != BatchStatus.IN_REVIEW:
        return ["Match the names and teams first."]
    rows = ImportRow.objects.filter(batch=batch_id).order_by("line_no")
    lines = [Line(*row) for row in rows.values_list("line_no", "raw", "parsed")]
    sheet = assemble(lines)
    names = ImportName.objects.filter(batch=batch_id).values_list("printed_name", "printed_team", "person_id")
    people = {(name, team): person for name, team, person in names}
    teams = dict(ImportTeam.objects.filter(batch=batch_id).values_list("printed_team", "team_id"))

    blockers = []
    if fix := must_fix(lines, SetKind.values):
        blockers.append(f"Fix the sheet first: {'; '.join(map(str, fix))}.")
    if pending := list(people.values()).count(None) + list(teams.values()).count(None):
        blockers.append(f"{pending} names and teams still need a decision.")
    blockers += _same_person_twice(sheet, people, teams)
    if has_release(sheet.release):
        blockers.append(f"{sheet.release} is already in the catalog.")
    return blockers


def _same_person_twice(sheet: Sheet, people: dict, teams: dict) -> list[str]:
    """Two players on one card can't be one person on one team, so one of them was linked wrongly."""
    problems = []
    for s in sheet.sets:
        for card in s.cards:
            # None = not decided yet, or "?". A card without teams can't show one person twice either.
            linked = Counter(
                (people.get((name, team)), teams.get(team) if team else "") for name, team in card.people
            )
            if any(count > 1 and None not in pair for pair, count in linked.items()):
                printed = " and ".join(name for name, _ in card.people)
                problems.append(f"{s.name}, card {card.number}: {printed} can't be the same person.")
    return problems


@dataclass(frozen=True)
class NameCounts:
    linked: int
    confirmed: int
    review: int
    not_found: int


@dataclass(frozen=True)
class Choice:
    person: PersonSummary
    evidence: Evidence | None  # None = nothing: the admin picked someone who wasn't offered


@dataclass(frozen=True)
class NameToReview:
    """A printed name, and who it could be. The choices are best first, and can be empty."""

    id: int
    printed_name: str
    printed_team: str
    choices: list[Choice]
    person_id: int | None  # None = an admin has to decide
    decision: Decision
    suggested_id: int | None = None  # who it most likely is, for an admin to agree with

    @property
    def printed(self) -> str:
        return name_and_team(self.printed_name, self.printed_team)

    @property
    def evidence(self) -> Evidence | None:
        """What the best choice has going for it. None = nobody has the name or one like it."""
        return self.choices[0].evidence if self.choices else None

    @property
    def found(self) -> bool:
        return _found([choice.evidence for choice in self.choices])

    @property
    def why(self) -> str:
        if self.evidence == Evidence.NO_ROSTER and not self.printed_team:
            return WHY_WITHOUT_TEAM
        return WHY[self.evidence]


@dataclass(frozen=True)
class TeamToReview:
    """A printed team, and which one it could be. The choices are best first, and can be empty."""

    id: int
    printed_team: str
    choices: list[tuple[int, str]]  # (team, its name)
    team_id: int | None  # None = an admin has to decide
    decision: Decision


@dataclass(frozen=True)
class Link:
    """A name that was linked without asking."""

    id: int
    printed_name: str
    printed_team: str
    person: PersonSummary

    @property
    def printed(self) -> str:
        return name_and_team(self.printed_name, self.printed_team)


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


def pending_names(batch_id: int) -> list[NameToReview]:
    """Every name that still needs a decision, in the order of the sheet. Ones with a suggestion come last."""
    return sorted(_names(batch_id, decided=False), key=lambda name: name.suggested_id is not None)


def decided_names(batch_id: int) -> list[NameToReview]:
    """Every name that is linked, by the app or an admin, to look through or change."""
    return _names(batch_id, decided=True)


def _names(batch_id: int, decided: bool) -> list[NameToReview]:
    names = list(ImportName.objects.filter(batch=batch_id, person__isnull=not decided).order_by("pk"))
    linked = {name.person_id for name in names if name.person_id}
    people = person_summaries(linked | {c["person_id"] for name in names for c in name.candidates})
    likely = set() if decided else _likely(batch_id, people)

    def choices(name: ImportName) -> list[Choice]:
        # Someone added by mistake can be gone again.
        offered = [c for c in name.candidates if c["person_id"] in people]
        found = [Choice(people[c["person_id"]], Evidence(c["evidence"])) for c in offered]
        if name.person_id and name.person_id not in {c["person_id"] for c in offered}:
            found.insert(0, Choice(people[name.person_id], None))
        return found

    return [
        NameToReview(
            name.pk,
            name.printed_name,
            name.printed_team,
            choices(name),
            name.person_id,
            Decision(name.decision),
            suggest([Candidate(**c) for c in name.candidates if c["person_id"] in people], name.printed_team, likely),
        )
        for name in names
    ]


def _likely(batch_id: int, people: dict[int, PersonSummary]) -> set[int]:
    """The people this import's release would show."""
    start = ImportBatch.objects.values_list(Left("sheet", 300), flat=True).get(pk=batch_id)
    year = parse(start).year
    if year is None:
        return set()
    return {
        pk for pk, person in people.items() if is_likely(year, [season for _, season in person.teams], person.last_year)
    }


def review_teams(batch_id: int, decided: bool) -> list[TeamToReview]:
    """The teams that are linked, or the ones that still need a decision, in the order of the sheet."""
    rows = ImportTeam.objects.filter(batch=batch_id, team__isnull=not decided).order_by("pk")
    teams = list(rows.annotate(category=F("batch__category")))
    if not teams:
        return []
    known = team_names(teams[0].category)
    return [
        TeamToReview(
            team.pk,
            team.printed_team,
            # The one it is linked to first, and each once.
            [(pk, known[pk]) for pk in dict.fromkeys([team.team_id, *team.candidates]) if pk in known],
            team.team_id,
            Decision(team.decision),
        )
        for team in teams
    ]


def team_choices(batch_id: int) -> list[str]:
    """Every team an admin can pick by name."""
    return list(team_names(ImportBatch.objects.values_list("category", flat=True).get(pk=batch_id)).values())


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
    """What an admin last decided for the same names and teams, on any sheet.

    A name without a team is asked about on every sheet, because the name alone proves nothing.
    """
    printed = [(name, team) for name, team in printed if team]
    rows = list(
        ImportName.objects.filter(decision__in=DECIDED)
        .exclude(printed_team="")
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


def confirmed_teams(printed: Collection[str], category_id: int) -> dict[str, int]:
    """Which team an admin last said each of these is, on any sheet of the same sport."""
    decided = ImportTeam.objects.filter(decision__in=DECIDED, batch__category=category_id).order_by("pk")
    rows = list(decided.values_list("printed_team", "team_id"))
    if not rows:
        return {}
    plain = {text: squash(name) for text, name in normed([*printed, *(team for team, _ in rows)]).items()}
    answers = {plain[team]: team_id for team, team_id in rows}
    return {team: answers[plain[team]] for team in printed if plain[team] in answers}
