from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from privacy.services import delete_unconfirmed
from shared.errors import Unavailable


class Command(BaseCommand):
    help = "Deletes accounts that are more than 7 days old, whose address was never confirmed and that nobody signed in to."

    def handle(self, **options):
        try:
            self.stdout.write(f"Deleted {delete_unconfirmed(timezone.now())} accounts that nobody confirmed")
        except Unavailable as error:
            raise CommandError(str(error)) from None
