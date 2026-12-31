from django.core.management.base import BaseCommand, CommandError

from accounts.queries import find_user
from privacy.services import delete_user
from shared.errors import NotFound, Refused, Unavailable


class Command(BaseCommand):
    help = "Deletes someone's account with everything in it, as their own button does. It can't be undone."

    def add_arguments(self, parser):
        parser.add_argument("name", help="their username or email")
        parser.add_argument("--yes", action="store_true", help="delete it")

    def handle(self, name, yes, **options):
        try:
            user = find_user(name)
            who = f"the account of {user.username}, number {user.pk}, made on {user.created_at:%Y-%m-%d}"
            if yes:
                delete_user(user)
        except (NotFound, Refused, Unavailable) as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"Deleted {who}" if yes else f"This is {who}. Add --yes to delete it.")
