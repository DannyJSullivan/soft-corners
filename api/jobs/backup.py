"""An encrypted copy of the whole database, as one file."""

import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

KEEP = timedelta(days=30)
NAME = "soft-corners-%Y-%m-%d-%H%M%S.dump.age"


class BackupFailed(Exception):
    pass


def save_backup(folder: Path, public_key: str, database: dict, now: datetime) -> Path:
    """Saves a new backup, then deletes the ones that are too old.

    The copy is encrypted before it reaches the disk. `database` is one of Django's DATABASES.
    """
    if not public_key:
        raise BackupFailed("BACKUP_PUBLIC_KEY is not set.")
    if not folder.is_dir():
        raise BackupFailed(f"There is no folder {folder}.")

    backup = folder / now.strftime(NAME)
    unfinished = backup.with_suffix(".part")
    try:
        _dump(database, public_key, unfinished)
        unfinished.rename(backup)
    finally:
        unfinished.unlink(missing_ok=True)

    # Only after a new one is safe, so failing for a month never leaves you with none.
    for old in folder.glob("soft-corners-*.dump.age"):
        if _saved_at(old) < now.replace(tzinfo=None) - KEEP:
            old.unlink()
    return backup


def _dump(database: dict, public_key: str, file: Path) -> None:
    dump = subprocess.Popen(
        ["pg_dump", "--format=custom", "--no-owner", "--no-privileges"],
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


def _saved_at(backup: Path) -> datetime:
    try:
        return datetime.strptime(backup.name, NAME)
    except ValueError:
        return datetime.max  # not one of ours, so never delete it
