"""Every write to the catalog."""

from django.db import transaction

from catalog.models import (
    Card,
    CardPerson,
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
from catalog.rules import BASE, number_sort, slug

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
    return release, cards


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
            parallel = Parallel(
                set=card_set, name=p.name, print_run=p.print_run, found_in=list(p.found_in), sort_order=order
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
