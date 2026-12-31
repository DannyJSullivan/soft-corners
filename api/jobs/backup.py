"""An encrypted copy of the whole database, as one file, and a second copy of it in R2."""

import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from integrations.file_storage.r2 import Bucket
from stats.models import StatLine

KEEP = timedelta(days=30)
NAME = "soft-corners-%Y-%m-%d-%H%M%S.dump.age"
ANY_NAME = "soft-corners-*.dump.age"


class BackupFailed(Exception):
    pass


def save_backup(folder: Path, public_key: str, database: dict, now: datetime, game_rows: bool) -> Path:
    """The copy is encrypted before it reaches the disk. `database` is one of Django's DATABASES.
    Without `game_rows`, the table of game stats is in the backup but empty.
    """
    if not public_key:
        raise BackupFailed("BACKUP_PUBLIC_KEY is not set.")
    if not folder.is_dir():
        raise BackupFailed(f"There is no folder {folder}.")

    backup = folder / now.strftime(NAME)
    unfinished = backup.with_suffix(".part")
    try:
        _dump(database, public_key, unfinished, game_rows)
        unfinished.rename(backup)
    finally:
        unfinished.unlink(missing_ok=True)

    return backup


def delete_old(folder: Path, now: datetime) -> int:
    """Deletes the backups that are too old, and returns how many.

    Run it before a new backup, so that one that fails can't stop it. The newest stays however old it is, so
    failing for a month never leaves you with none.
    """
    for unfinished in folder.glob("soft-corners-*.part"):  # from a run that was cut off
        unfinished.unlink()
    ours = sorted((saved_at, file) for file in folder.glob(ANY_NAME) if (saved_at := _saved_at(file)))
    old = [file for saved_at, file in ours[:-1] if saved_at < now.replace(tzinfo=None) - KEEP]
    for file in old:
        file.unlink()
    return len(old)


def send_missing(folder: Path, bucket: Bucket) -> list[str]:
    """Sends every backup that the bucket doesn't have, so a night that failed is made up the next.

    The newest goes first. The bucket's own rules lock each file and delete it later.
    """
    there = bucket.file_names()
    missing = sorted((file for file in folder.glob(ANY_NAME) if file.name not in there), reverse=True)
    for file in missing:
        bucket.save(file)
    return [file.name for file in missing]


def _dump(database: dict, public_key: str, file: Path, game_rows: bool) -> None:
    left_out = [] if game_rows else [f"--exclude-table-data={StatLine._meta.db_table}"]
    dump = subprocess.Popen(
        ["pg_dump", "--format=custom", "--no-owner", "--no-privileges", *left_out],
        stdout=subprocess.PIPE,
        env=os.environ | _connection(database),
    )
    encrypt = subprocess.run(["age", "--encrypt", "--recipient", public_key, "--output", file], stdin=dump.stdout)
    dump.stdout.close()  # if age stopped early, this stops pg_dump too
    if dump.wait() or encrypt.returncode:
        raise BackupFailed("The backup was not saved. The reason should be above.")


def _connection(database: dict) -> dict[str, str]:
    """The settings pg_dump reads from its environment, because other programs can see its arguments."""
    names = {"HOST": "PGHOST", "PORT": "PGPORT", "USER": "PGUSER", "PASSWORD": "PGPASSWORD", "NAME": "PGDATABASE"}
    settings = {names[key]: str(database[key]) for key in names if database.get(key)}
    # From the end of the address: sslmode is PGSSLMODE, and channel_binding is PGCHANNELBINDING.
    options = {
        f"PG{key.replace('_', '').upper()}": str(value)
        for key, value in database.get("OPTIONS", {}).items()
        if key in ("sslmode", "channel_binding")
    }
    return settings | options


def _saved_at(backup: Path) -> datetime | None:
    try:
        return datetime.strptime(backup.name, NAME)
    except ValueError:
        return None  # not one of ours, so never delete it
