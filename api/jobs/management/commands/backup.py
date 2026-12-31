from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from integrations.file_storage.r2 import Bucket, StorageError
from jobs import backup


class Command(BaseCommand):
    help = "Deletes the folder's old copies, then saves an encrypted copy of the database in it and in R2."

    def add_arguments(self, parser):
        parser.add_argument("folder", type=Path)

    def handle(self, folder, **options):
        now = timezone.now()
        self.stdout.write(f"Deleted {backup.delete_old(folder, now)} old copies")
        try:
            saved = backup.save_backup(
                folder,
                settings.BACKUP_PUBLIC_KEY,
                connection.settings_dict,
                now,
                settings.BACKUP_GAME_ROWS,
            )
        except backup.BackupFailed as error:
            raise CommandError(str(error)) from None
        what = "with" if settings.BACKUP_GAME_ROWS else "without"
        self.stdout.write(f"Saved {saved} ({saved.stat().st_size / 1_000_000:.1f} MB), {what} game rows")

        # The Pi's compose.yaml won't start without the R2 settings, so only local runs stop here.
        if not settings.R2_BACKUP_BUCKET:
            self.stdout.write("Not sent to R2, because R2_BACKUP_BUCKET is not set.")
            return
        try:
            bucket = Bucket(
                settings.R2_ENDPOINT,
                settings.R2_BACKUP_BUCKET,
                settings.R2_BACKUP_KEY_ID,
                settings.R2_BACKUP_SECRET,
            )
            sent = backup.send_missing(folder, bucket)
        except StorageError as error:
            raise CommandError(f"{error}\nThe copy in {folder} is safe. The next backup sends it again.") from None
        self.stdout.write(f"Sent to R2: {', '.join(sent)}")
