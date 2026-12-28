from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from jobs import backup


class Command(BaseCommand):
    help = "Saves an encrypted copy of the database in a folder, and deletes copies older than 30 days."

    def add_arguments(self, parser):
        parser.add_argument("folder", type=Path)

    def handle(self, folder, **options):
        try:
            saved = backup.save_backup(
                folder, settings.BACKUP_PUBLIC_KEY, connection.settings_dict, timezone.now()
            )
        except backup.BackupFailed as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"Saved {saved} ({saved.stat().st_size / 1_000_000:.1f} MB)")
