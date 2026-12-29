from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from inventory.services import tidy_photos
from shared.errors import Refused, Unavailable


class Command(BaseCommand):
    help = "Deletes photo files that no card has. Removing a photo deletes them too, so there are rarely any."

    def handle(self, **options):
        try:
            self.stdout.write(f"Deleted {tidy_photos(timezone.now())} photo files that no card has")
        except (Refused, Unavailable) as error:
            raise CommandError(str(error)) from None
