from django.core.management.base import BaseCommand

from importing import queries
from jobs.management.commands.match_names import describe

PLAYER_PAGE = "https://www.milb.com/player/{}"


class Command(BaseCommand):
    help = "Lists automatic links to check by hand against MiLB.com, the riskiest first."

    def add_arguments(self, parser):
        parser.add_argument("import_id", type=int)
        parser.add_argument("--count", type=int, default=50)

    def handle(self, import_id, count, **options):
        for number, link in enumerate(queries.links_to_check(import_id, count), 1):
            self.stdout.write(f"{number}. {link.printed_name} - {link.printed_team} (name {link.id})")
            self.stdout.write(f"   {describe(link.person)}")
            self.stdout.write(f"   {PLAYER_PAGE.format(link.person.mlb_id)}")
