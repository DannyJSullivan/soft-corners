from itertools import groupby

from django.core.management.base import BaseCommand, CommandError

from importing import queries, services


class Command(BaseCommand):
    help = "Links the names of a saved set sheet to people, and lists the ones to decide. Safe to repeat."

    def add_arguments(self, parser):
        parser.add_argument("import_id", type=int)

    def handle(self, import_id, **options):
        try:
            services.match_names(import_id)
        except services.ImportRefused as error:
            raise CommandError(str(error)) from None

        counts = queries.name_counts(import_id)
        self.stdout.write(
            f"Import {import_id}: {counts.linked} names linked, {counts.confirmed} confirmed by you, "
            f"{counts.review} to review and {counts.not_found} not found"
        )
        order = list(queries.WHY)
        names = sorted(queries.pending_names(import_id), key=lambda name: order.index(name.evidence))
        for evidence, group in groupby(names, key=lambda name: name.evidence):
            group = list(group)
            self.stdout.write(f"\n{queries.WHY[evidence]} ({len(group)})")
            for name in group:
                self.stdout.write(f"  name {name.id}: {name.printed_name} - {name.printed_team}")
                for choice in name.choices:
                    self.stdout.write(f"    person {describe(choice.person)}")


def describe(person) -> str:
    return (
        f"{person.id}: {person.name}, born {person.birth_date or 'unknown'}, "
        f"played {person.first_year or '?'} to {person.last_year or '?'}, {person.seasons or 'no rosters'}"
    )
