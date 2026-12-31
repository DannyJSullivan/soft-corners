from django.core.management.base import BaseCommand, CommandError

from accounts.queries import find_user
from accounts.services import close_account, reopen_account
from shared.errors import NotFound, Refused


class Command(BaseCommand):
    help = "Signs someone out and keeps them out. Their cards and photos stay as they are."

    def add_arguments(self, parser):
        parser.add_argument("name", help="their username or email")
        parser.add_argument("--undo", action="store_true", help="let them sign in again")

    def handle(self, name, undo, **options):
        try:
            user = find_user(name)
            reopen_account(user) if undo else close_account(user)
        except (NotFound, Refused) as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"{'Opened' if undo else 'Closed'} the account of {user.username}, number {user.pk}")
