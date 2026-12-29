"""Every write to the catalog."""

from collections import defaultdict

from django.db import transaction
from django.db.models import Value

from catalog.models import (
    Card,
    CardPerson,
    CardSearch,
    CardSet,
    CardTeam,
    CardVariant,
    Manufacturer,
    Parallel,
    Release,
    ReleaseStatus,
    SetKind,
)
from catalog.ports import NewRelease, NewSet
from catalog.rules import BASE, color_and_finish, number_sort, plain_words, slug
from people.queries import norm

SIGNED = {SetKind.AUTOGRAPH, SetKind.AUTO_RELIC}
WITH_RELIC = {SetKind.RELIC, SetKind.AUTO_RELIC}

BATCH = 5000


def add_release(new: NewRelease) -> tuple[Release, dict[tuple[str, str], Card]]:
    """Publishes a whole release, or nothing. Returns it, and each card by its set's name and number."""
    with transaction.atomic():
        maker, _ = Manufacturer.objects.get_or_create(name=new.maker)
        release = Release.objects.create(
            key=slug(new.name),
            category_id=new.category_id,
            manufacturer=maker,
            brand=new.brand,
            name=new.name,
            year=new.year,
            season_label=new.season_label,
            released_on=new.released_on,
            status=ReleaseStatus.PUBLISHED,
        )
        sets, cards = {}, {}
        # A variation points at the set it varies, and its cards at that set's cards.
        _add_sets(release, [s for s in new.sets if not s.varies], sets, cards)
        _add_sets(release, [s for s in new.sets if s.varies], sets, cards, {s.name: s for s in new.sets})
        _add_people_and_teams(new, cards)
        _add_variants(new, sets, cards)
        rebuild_search(release)
    return release, cards


def rebuild_search(release: Release) -> int:
    """Writes the search text of each card in a published release. Returns how many cards it has."""
    cards = Card.objects.filter(set__release=release, set__release__status=ReleaseStatus.PUBLISHED)
    names, teams = defaultdict(dict), defaultdict(dict)  # dicts, because they drop repeats and keep the order
    people = CardPerson.objects.filter(card__in=cards).order_by("position")
    for card, *both in people.values_list("card_id", "printed_name", "person__display_name"):
        names[card] |= dict.fromkeys(both)
    for card, team in CardTeam.objects.filter(card__in=cards).order_by("pk").values_list("card_id", "team__name"):
        teams[card][team] = None

    rows = []
    for pk, number, title, card_set in cards.values_list("pk", "number", "title", "set__name"):
        said = (release.year, release.brand, release.name, card_set, title or "", *names[pk], *teams[pk], number)
        rows.append(
            CardSearch(
                card_id=pk,
                category_id=release.category_id,
                release_id=release.pk,
                year=release.year,
                number=number,
                doc=norm(Value(plain_words(" ".join(map(str, said))))),
            )
        )
    CardSearch.objects.bulk_create(
        rows,
        batch_size=BATCH,
        update_conflicts=True,
        unique_fields=["card"],
        update_fields=["category_id", "release_id", "year", "number", "doc"],
    )
    return len(rows)


def rebuild_colors() -> int:
    """Works out every parallel's color and finish again. Returns how many changed."""
    changed = []
    for parallel in Parallel.objects.filter(is_base=False).only("name", "color", "finish"):
        found = color_and_finish(parallel.name)
        if found != (parallel.color, parallel.finish):
            parallel.color, parallel.finish = found
            changed.append(parallel)
    Parallel.objects.bulk_update(changed, ["color", "finish"], batch_size=BATCH)
    return len(changed)


def _add_sets(
    release: Release,
    new_sets: list[NewSet],
    sets: dict[str, CardSet],
    cards: dict[tuple[str, str], Card],
    varied: dict[str, NewSet] | None = None,
) -> None:
    """Saves these sets with their cards, and adds them to `sets` and `cards`."""
    for s in new_sets:
        parent = sets[s.varies] if s.varies else None
        sets[s.name] = CardSet(release=release, key=slug(s.name), name=s.name, kind=s.kind, parent_set=parent)
    CardSet.objects.bulk_create(sets[s.name] for s in new_sets)

    added = {}
    for s in new_sets:
        regular = {card.number: card for card in varied[s.varies].cards} if s.varies else {}
        for card in s.cards:
            # Some variations show someone else than the regular card with their number.
            same = card.number in regular and card.shows_the_same_as(regular[card.number])
            added[s.name, card.number] = Card(
                set=sets[s.name],
                number=card.number,
                number_sort=number_sort(card.number),
                title=card.title or None,
                variation_of_card=cards[s.varies, card.number] if same else None,
                is_rookie=card.is_rookie,
                marks=list(card.marks),
                has_autograph=s.kind in SIGNED,
                has_relic=s.kind in WITH_RELIC,
            )
    Card.objects.bulk_create(added.values(), batch_size=BATCH)
    cards |= added


def _add_people_and_teams(new: NewRelease, cards: dict[tuple[str, str], Card]) -> None:
    people, teams = [], []
    for s in new.sets:
        for card in s.cards:
            saved = cards[s.name, card.number]
            # One player shown with two teams is one person and two teams.
            names = {}
            for person in card.people:
                names.setdefault(person.person_id, person.printed_name)
            people += [
                CardPerson(card=saved, position=n, person_id=person, printed_name=name, signed=s.kind in SIGNED)
                for n, (person, name) in enumerate(names.items(), 1)
            ]
            teams += [
                CardTeam(card=saved, team_id=p.team_id, person_id=p.person_id) for p in card.people if p.team_id
            ]
            if card.team_id:
                teams.append(CardTeam(card=saved, team_id=card.team_id))
    CardPerson.objects.bulk_create(people, batch_size=BATCH)
    CardTeam.objects.bulk_create(teams, batch_size=BATCH)


def _add_variants(new: NewRelease, sets: dict[str, CardSet], cards: dict[tuple[str, str], Card]) -> None:
    parallels, made = [], []  # made: each parallel with the cards it was made for
    for s in new.sets:
        card_set = sets[s.name]
        numbers = [card.number for card in s.cards]
        regular = Parallel(set=card_set, name=BASE, print_run=s.print_run, is_base=True)
        parallels.append(regular)
        made.append((regular, [cards[s.name, number] for number in numbers]))
        for order, p in enumerate(s.parallels, 1):
            color, finish = color_and_finish(p.name)
            parallel = Parallel(
                set=card_set,
                name=p.name,
                color=color,
                finish=finish,
                print_run=p.print_run,
                found_in=list(p.found_in),
                sort_order=order,
            )
            parallels.append(parallel)
            made.append((parallel, [cards[s.name, number] for number in numbers if number in p.numbers]))
    Parallel.objects.bulk_create(parallels, batch_size=BATCH)
    CardVariant.objects.bulk_create(
        [
            CardVariant(card=card, parallel=parallel, set_id=parallel.set_id)
            for parallel, its_cards in made
            for card in its_cards
        ],
        batch_size=BATCH,
    )
