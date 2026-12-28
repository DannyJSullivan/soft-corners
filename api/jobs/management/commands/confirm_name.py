from django.core.management.base import BaseCommand, CommandError

from importing import services
from importing.rules.sheet import name_and_team


class Command(BaseCommand):
    help = "Saves who a printed name is. match_names lists the numbers to use. Repeat it to change your answer."

    def add_arguments(self, parser):
        parser.add_argument("name_id", type=int)
        parser.add_argument("person_id", type=int)

    def handle(self, name_id, person_id, **options):
        try:
            name = services.confirm_name(name_id, person_id)
        except services.ImportRefused as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"{name_and_team(name.printed_name, name.printed_team)} is {name.person.display_name}")
