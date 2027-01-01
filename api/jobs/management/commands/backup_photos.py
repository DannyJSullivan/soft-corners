from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from inventory.ports import photo_store
from jobs.backup import BackupFailed
from jobs.photos import copy_photos
from shared.errors import Unavailable


class Command(BaseCommand):
    help = "Copies new photos from R2 to a folder, encrypted, and deletes copies of photos removed 30 days ago."
    requires_system_checks = []  # they ask the database for its version, and this job has none

    def add_arguments(self, parser):
        parser.add_argument("folder", type=Path)

    def handle(self, folder, **options):
        store = photo_store()
        if store is None:
            raise CommandError("R2_PHOTO_BUCKET is not set.")
        try:
            done = copy_photos(store, folder, settings.BACKUP_PUBLIC_KEY, timezone.now())
        except (BackupFailed, Unavailable) as error:
            raise CommandError(f"{error}\nThe next run copies what is still missing.") from None
        self.stdout.write(
            f"Copied {done.new} files. {done.removed} left R2, and {done.deleted} that left it long ago were deleted."
        )
