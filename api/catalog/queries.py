from collections import defaultdict
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field, replace

from django.contrib.postgres.search import SearchQuery
from django.db import connection, transaction
from django.db.models import Case, Count, Exists, F, IntegerField, OuterRef, Q, QuerySet, Subquery, Value, When
from django.db.models.functions import Coalesce, Lower

from catalog.models import (
    Card,
    CardPerson,
    CardSet,
    CardTeam,
    CardVariant,
    GraderGrade,
    Manufacturer,
    Parallel,
    Release,
    ReleaseStatus,
    SetKind,
)
from catalog.rules import (
    AUTOGRAPH,
    COLORS,
    MARKS,
    PRINT_RUNS,
    RELIC,
    ROOKIE,
    PrintRun,
    SearchText,
    Term,
    card_name,
    closest_word,
    grade_name,
    read_search,
    slug,
)
from people.models import Person, Team
from people.queries import norm

PAGE_SIZE = 25
MISSPELLED = 0.4  # how alike Postgres must find a word and a card. Its own default, 0.6, misses "ohtni".
KIND_ORDER = Case(*(When(set__kind=kind, then=n) for n, kind in enumerate(SetKind)), output_field=IntegerField())
FLAGGED = {
    ROOKIE: Q(is_rookie=True),
    AUTOGRAPH: Q(has_autograph=True),
    RELIC: Q(has_relic=True),
    **{mark: Q(marks__contains=[mark]) for mark in MARKS},
}


def has_release(name: str) -> bool:
    return Release.objects.filter(key=slug(name)).exists()


def maker_names() -> list[str]:
    return list(Manufacturer.objects.order_by("name").values_list("name", flat=True))


def published_releases() -> list[Release]:
    return list(Release.objects.filter(status=ReleaseStatus.PUBLISHED).order_by("-year", "name"))


def with_cards(people: QuerySet[Person]) -> QuerySet[Person]:
    """The same people, with how many cards the catalog has of each as `cards`."""
    of_them = CardPerson.objects.filter(person=OuterRef("pk"), card__cardsearch__isnull=False)
    counted = of_them.order_by().values("person").annotate(cards=Count("pk")).values("cards")
    return people.annotate(cards=Coalesce(Subquery(counted), 0))


# --- one card --------------------------------------------------------------------------


@dataclass(frozen=True)
class CardPlayer:
    id: int
    name: str  # as printed on the card


@dataclass(frozen=True)
class Version:
    """A card in one parallel."""

    id: int
    name: str
    is_base: bool
    color: str | None
    finish: str | None
    print_run: int | None


@dataclass(frozen=True)
class CardInfo:
    id: int
    name: str
    number: str
    title: str | None
    set_name: str
    kind: str
    release_id: int
    release_name: str
    is_rookie: bool
    marks: list[str]
    players: list[CardPlayer]
    teams: list[str]


@dataclass(frozen=True)
class CardSummary(CardInfo):
    version_count: int
    versions: list[Version]  # only the ones that fit, when a search asks for a color or print run


VERSION_FIELDS = ("pk", "parallel__name", "parallel__is_base", "parallel__color", "parallel__finish", "run")


def get_card(card_id: int) -> CardSummary | None:
    cards = _summaries(_published().filter(pk=card_id), Q())
    return cards[0] if cards else None


def _published() -> QuerySet[Card]:
    # Only the cards of a published release have search text.
    return Card.objects.filter(cardsearch__isnull=False)


def _versions() -> QuerySet[CardVariant]:
    return CardVariant.objects.annotate(run=Coalesce("print_run", "parallel__print_run"))


def _infos(cards: QuerySet[Card]) -> dict[int, CardInfo]:
    """These cards by ID, in the same order, in three queries however many there are."""
    cards = list(cards.select_related("set__release"))
    people, teams = defaultdict(list), defaultdict(dict)
    for card, *player in (
        CardPerson.objects.filter(card__in=cards).order_by("position").values_list("card_id", "person_id", "printed_name")
    ):
        people[card].append(CardPlayer(*player))
    for card, team in CardTeam.objects.filter(card__in=cards).order_by("pk").values_list("card_id", "team__name"):
        teams[card][team] = None
    return {
        card.pk: CardInfo(
            id=card.pk,
            name=card_name([p.name for p in people[card.pk]], list(teams[card.pk]), card.title),
            number=card.number,
            title=card.title,
            set_name=card.set.name,
            kind=card.set.get_kind_display(),
            release_id=card.set.release_id,
            release_name=card.set.release.name,
            is_rookie=card.is_rookie,
            marks=card.marks,
            players=people[card.pk],
            teams=list(teams[card.pk]),
        )
        for card in cards
    }


def _summaries(cards: QuerySet[Card], fits: Q) -> list[CardSummary]:
    """These cards with their versions, in four queries however many there are."""
    infos = _infos(cards)
    versions, counts = defaultdict(list), defaultdict(int)
    rows = _versions().filter(card__in=infos).order_by("parallel__sort_order", "pk")
    for card, fits_search, *version in rows.annotate(
        fits=Case(When(fits, then=True), default=False) if fits else Value(True)
    ).values_list("card_id", "fits", *VERSION_FIELDS):
        counts[card] += 1
        if fits_search:
            versions[card].append(Version(*version))
    return [
        CardSummary(**vars(info), version_count=counts[pk], versions=versions[pk]) for pk, info in infos.items()
    ]


def get_versions(version_ids: Collection[int]) -> dict[int, tuple[CardInfo, Version]]:
    """Each of these versions with its card, in four queries however many there are. An ID that isn't in a
    published release is left out."""
    rows = _versions().filter(pk__in=version_ids, card__cardsearch__isnull=False)
    versions = {row[1]: (row[0], Version(*row[1:])) for row in rows.values_list("card_id", *VERSION_FIELDS)}
    infos = _infos(_published().filter(pk__in={card for card, _ in versions.values()})) if versions else {}
    return {pk: (infos[card], version) for pk, (card, version) in versions.items()}


@dataclass(frozen=True)
class VersionName:
    """The words that tell a version apart from every other one, for a file that people can read and write."""

    release: str
    set: str
    number: str
    variation: str  # "" = the regular card
    parallel: str


def find_versions(names: Collection[VersionName]) -> dict[VersionName, Version | str]:
    """The version that each name stands for, or why there is none. Five queries however many there are."""
    releases = Release.objects.filter(status=ReleaseStatus.PUBLISHED, key__in={slug(name.release) for name in names})
    releases = {release.key: release for release in releases}
    sets = {(s.release_id, s.key): s for s in CardSet.objects.filter(release__in=releases.values())}
    named = {}
    for name in names:
        release = releases.get(slug(name.release))
        named[name] = release and sets.get((release.pk, slug(name.set)))
    used = {card_set.pk for card_set in named.values() if card_set}
    numbers = {name.number.lower() for name in names}
    cards = Card.objects.annotate(plain=Lower("number")).filter(set__in=used, plain__in=numbers)
    find_card = _finder(cards.values_list("pk", "set_id", "number", "variation_label"))
    find_parallel = _finder(Parallel.objects.filter(set__in=used).values_list("pk", "set_id", "name"))

    pairs = {}
    for name, card_set in named.items():
        if card_set:
            card = find_card(card_set.pk, name.number, name.variation)
            pairs[name] = card, find_parallel(card_set.pk, name.parallel)
    rows = _versions().filter(
        card__in={card for card, _ in pairs.values() if card},
        parallel__in={parallel for _, parallel in pairs.values() if parallel},
    )
    versions = {(card, p): Version(*row) for card, p, *row in rows.values_list("card_id", "parallel_id", *VERSION_FIELDS)}

    def look_up(name: VersionName) -> Version | str:
        release = releases.get(slug(name.release))
        if release is None:
            return f"The catalog has no release called “{name.release}”."
        if name not in pairs:
            return f"{release.name} has no set called “{name.set}”."
        if pairs[name][0] is None:
            variation = f" with the variation “{name.variation}”" if name.variation else ""
            return f"{named[name].name} has no card number {name.number}{variation}."
        return versions.get(pairs[name]) or f"Card {name.number} has no parallel called “{name.parallel}”."

    return {name: look_up(name) for name in names}


def _finder(rows: Iterable[tuple]) -> Callable[..., int | None]:
    """Looks up the ID that each row starts with by the rest of it. Capitals only matter when two rows differ in
    nothing else."""

    def plain(names: tuple) -> tuple:
        return tuple(str(name).lower() for name in names)

    exact, alike = {}, defaultdict(list)
    for pk, *names in rows:
        exact[tuple(names)] = pk
        alike[plain(names)].append(pk)

    def find(*names) -> int | None:
        found = alike.get(plain(names), ())
        return exact.get(names) or (found[0] if len(found) == 1 else None)

    return find


# --- search ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Filters:
    q: str = ""
    player: int | None = None
    team: int | None = None
    release: int | None = None
    set: int | None = None
    kinds: tuple[SetKind, ...] = ()
    marks: tuple[str, ...] = ()
    color: str | None = None
    print_runs: tuple[PrintRun, ...] = ()
    page: int = 1


@dataclass(frozen=True)
class Choice:
    """One checkbox, and how many results it would give."""

    value: str
    label: str
    count: int


@dataclass(frozen=True)
class SearchResults:
    cards: list[CardSummary]
    card_count: int
    version_count: int
    page_count: int
    player: str | None  # the name of the player that was asked for
    kinds: list[Choice]
    print_runs: list[Choice]
    # Each misspelled word, and what was searched for instead.
    corrected: dict[str, str] = field(default_factory=dict)


def search_cards(filters: Filters) -> SearchResults:
    """One page of the cards that fit, each of them once.

    A color, a print run and the name of a parallel must all fit the same version of a card.
    """
    search, required, corrected = _look_up(read_search(filters.q))
    version = _version_fits(search, required, filters.color)
    runs = Q()
    for run in filters.print_runs:
        runs |= _in_group(run)

    # The count beside a checkbox leaves out the other checkboxes of its own group.
    any_kind = _cards_that_fit(filters, search, required)
    of_kind = any_kind.filter(set__kind__in=filters.kinds) if filters.kinds else any_kind
    both = version & runs
    kinds = _with_version(any_kind, both).values_list("set__kind").annotate(Count("pk")).order_by()
    kinds = dict(kinds)
    groups = Case(*(When(_in_group(run), then=Value(run.value)) for run in PrintRun))
    print_runs = _versions().filter(version, card__in=of_kind).values_list(groups).annotate(Count("pk")).order_by()
    print_runs = dict(print_runs)

    card_count = sum(count for kind, count in kinds.items() if not filters.kinds or kind in filters.kinds)
    version_count = sum(
        count for run, count in print_runs.items() if not filters.print_runs or run in filters.print_runs
    )
    start = (filters.page - 1) * PAGE_SIZE
    page = _with_version(of_kind, both).order_by(*_best_first(filters, search))[start : start + PAGE_SIZE]
    player = Person.objects.filter(pk=filters.player).values_list("display_name", flat=True).first
    return SearchResults(
        cards=_summaries(page, both) if start < card_count else [],
        card_count=card_count,
        version_count=version_count,
        page_count=-(-card_count // PAGE_SIZE),
        player=player() if filters.player else None,
        kinds=[
            Choice(kind, kind.label, kinds.get(kind, 0))
            for kind in SetKind
            if kind in kinds or kind in filters.kinds
        ],
        print_runs=[
            Choice(run, label, print_runs.get(run, 0))
            for run, (label, *_) in PRINT_RUNS.items()
            if run in print_runs or run in filters.print_runs
        ],
        corrected=corrected,
    )


def _phrase(text: str) -> SearchQuery:
    return SearchQuery(norm(Value(text)), config="simple", search_type="phrase")


def _look_up(search: SearchText) -> tuple[SearchText, frozenset[Term], dict[str, str]]:
    """Corrects the words that are on no card, and says which words only a card's own text can have.

    The rest are colors, flags and words from the names of parallels.
    """
    if not search.terms:
        return search, frozenset(), {}
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT EXISTS (SELECT 1 FROM card_search WHERE tsv @@ phraseto_tsquery('simple', norm(t))),
                   EXISTS (SELECT 1 FROM parallel WHERE NOT is_base
                           AND to_tsvector('simple', norm(name)) @@ phraseto_tsquery('simple', norm(t)))
            FROM unnest(%s::text[]) WITH ORDINALITY AS terms (t, n) ORDER BY n
            """,
            [[term.text for term in search.terms]],
        )
        found = cursor.fetchall()
    words = dict(zip(search.terms, found, strict=True))
    unknown = [t.text for t, places in words.items() if not any(places) and not t.color and not t.flag]
    corrected = _corrected(unknown) if unknown else {}
    terms, required = [], set()
    for term, (_, on_parallel) in words.items():
        if term.text in corrected:
            term = Term(corrected[term.text])
        terms.append(term)
        if not (term.color or term.flag or on_parallel):
            required.add(term)
    return replace(search, terms=tuple(terms)), frozenset(required), corrected


def _corrected(words: list[str]) -> dict[str, str]:
    """The nearest word on a card, for each word that has one."""
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SELECT set_config('pg_trgm.word_similarity_threshold', %s, true)", [str(MISSPELLED)])
        cursor.execute(
            """
            SELECT t, norm(t), array(
              SELECT word FROM card_search, unnest(string_to_array(doc, ' ')) word
              WHERE doc %%> norm(t) GROUP BY word ORDER BY similarity(word, norm(t)) DESC, word LIMIT 20)
            FROM unnest(%s::text[]) t
            """,
            [words],
        )
        nearest = {word: closest_word(plain, others) for word, plain, others in cursor.fetchall()}
    return {word: other for word, other in nearest.items() if other}


def _in_group(run: PrintRun) -> Q:
    _, lowest, highest = PRINT_RUNS[run]
    return Q(run__isnull=True) if lowest is None else Q(run__range=(lowest, highest))


def _version_fits(search: SearchText, required: frozenset[Term], color: str | None) -> Q:
    """What a version must be. Empty when any version will do."""
    fits = Q()
    if color:
        fits &= Q(parallel__color=color)
    if search.print_run is not None:
        fits &= Q(run=search.print_run)
    for term in search.terms:
        if term in required or term.flag:
            continue
        # "Red" can be a parallel, or part of Red Sox.
        if term.color:
            on_version = Q(parallel__color=term.color)
        else:
            on_version = Q(parallel__is_base=False) & Q(parallel__in=_parallels_named(term.text))
        fits &= on_version | Q(card__cardsearch__tsv=_phrase(term.text))
    return fits


def _parallels_named(text: str) -> QuerySet[Parallel]:
    return Parallel.objects.annotate(plain=norm("name")).filter(plain__search=_phrase(text))


def _cards_that_fit(filters: Filters, search: SearchText, required: frozenset[Term]) -> QuerySet[Card]:
    """Everything but the type and what a version must be."""
    cards = _published()
    for term in search.terms:
        if term in required:
            cards = cards.filter(cardsearch__tsv=_phrase(term.text))
        elif term.flag:
            cards = cards.filter(FLAGGED[term.flag] | Q(cardsearch__tsv=_phrase(term.text)))
    if filters.release:
        cards = cards.filter(set__release=filters.release)
    if filters.set:
        cards = cards.filter(set=filters.set)
    if filters.player:
        cards = cards.filter(Exists(CardPerson.objects.filter(card=OuterRef("pk"), person=filters.player)))
    if filters.team:
        cards = cards.filter(Exists(CardTeam.objects.filter(card=OuterRef("pk"), team=filters.team)))
    marked = Q()
    for mark in filters.marks:
        marked |= FLAGGED[mark]
    return cards.filter(marked)


def _with_version(cards: QuerySet[Card], fits: Q) -> QuerySet[Card]:
    return cards.filter(Exists(_versions().filter(fits, card=OuterRef("pk")))) if fits else cards


def _best_first(filters: Filters, search: SearchText) -> list:
    """The best match first, then a player's plain base card before the inserts and autographs. Without a
    search or a player, checklist order."""
    order = []
    if search.years:
        order.append(Case(When(set__release__year__in=search.years, then=0), default=1))
    # Someone looking for Tyler Black wants him before another Tyler's black parallel.
    order += [
        Case(When(cardsearch__tsv=_phrase(term.text), then=0), default=1) for term in search.terms if term.color
    ]
    if search.terms or filters.player:
        order += [KIND_ORDER, Case(When(title=None, then=0), default=1)]
    return [
        *order,
        F("set__release__year").desc(),
        "set__release",
        "set",
        F("number_sort").asc(nulls_last=True),
        "number",
        "pk",
    ]


# --- the choices in each filter --------------------------------------------------------


@dataclass(frozen=True)
class Option:
    id: int
    name: str


@dataclass(frozen=True)
class ReleaseOption:
    id: int
    name: str
    sets: list[Option]


@dataclass(frozen=True)
class FilterOptions:
    releases: list[ReleaseOption]
    teams: list[Option]
    colors: list[str]
    marks: list[str]


def filter_options() -> FilterOptions:
    """Only what some published card has."""
    sets = defaultdict(list)
    for release, *option in CardSet.objects.order_by("pk").values_list("release_id", "pk", "name"):
        sets[release].append(Option(*option))
    teams = Team.objects.filter(Exists(CardTeam.objects.filter(team=OuterRef("pk")))).order_by("name", "pk")
    colors = set(Parallel.objects.exclude(color=None).values_list("color", flat=True).distinct())
    marks = (ROOKIE, *MARKS)
    used = Card.objects.aggregate(**{f"mark_{n}": Count("pk", filter=FLAGGED[m]) for n, m in enumerate(marks)})
    return FilterOptions(
        releases=[ReleaseOption(r.pk, r.name, sets[r.pk]) for r in published_releases()],
        teams=[Option(*row) for row in teams.values_list("pk", "name")],
        colors=sorted(color for color in COLORS if color in colors),
        marks=[mark for n, mark in enumerate(marks) if used[f"mark_{n}"]],
    )


@dataclass(frozen=True)
class GraderOption:
    id: int
    code: str
    name: str
    grades: list[Option]  # best first. Each is named with its company, such as "PSA 9".


def list_graders() -> list[GraderOption]:
    graders = {}
    grades = GraderGrade.objects.select_related("grader").order_by("grader__sort_order", "grader", "sort_order")
    for grade in grades:
        grader = grade.grader
        option = graders.setdefault(grader.pk, GraderOption(grader.pk, grader.code, grader.name, []))
        option.grades.append(Option(grade.pk, grade_name(grader.code, grade.label)))
    return list(graders.values())
