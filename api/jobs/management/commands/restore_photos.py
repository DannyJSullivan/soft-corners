import sys
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from inventory.ports import photo_store
from jobs.backup import BackupFailed
from jobs.photos import restore_photos
from shared.errors import Unavailable


class Command(BaseCommand):
    help = "Puts copied photos back in R2. scripts/restore-photos asks for the private key and sends it here."

    def add_arguments(self, parser):
        parser.add_argument("folder", type=Path)

    def handle(self, folder, **options):
        store = photo_store()
        if store is None:
            raise CommandError("R2_PHOTO_BUCKET is not set.")
        try:
            saved, there = restore_photos(folder, store, sys.stdin.readline().strip())
        except (BackupFailed, Unavailable) as error:
            raise CommandError(f"{error}\nRun it again to put back what is still missing.") from None
        self.stdout.write(f"Put {saved} files in {settings.R2_PHOTO_BUCKET}. {there} were there already.")
