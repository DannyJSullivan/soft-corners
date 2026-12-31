from django.core.management.base import BaseCommand, CommandError

from privacy.queries import accounts_to_delete_again
from privacy.services import delete_again
from shared.errors import Unavailable


class Command(BaseCommand):
    help = "Run this after putting back a backup. It lists the accounts in it that were deleted since."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="delete them again")

    def handle(self, yes, **options):
        try:
            if yes:
                self.stdout.write(f"Deleted {delete_again()} accounts again")
                return
            users = accounts_to_delete_again()
        except Unavailable as error:
            raise CommandError(str(error)) from None
        for user in users:
            self.stdout.write(f"{user.pk}, made on {user.created_at:%Y-%m-%d}")
        self.stdout.write(f"{len(users)} accounts to delete again{'. Add --yes to do it.' if users else ''}")
