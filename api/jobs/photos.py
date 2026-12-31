"""The nightly copy of every photo, each file encrypted by itself, and the way back."""

import os
import subprocess
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from inventory.ports import PhotoStore
from inventory.rules.photos import KEPT
from jobs.backup import BackupFailed

KEEP_REMOVED = timedelta(days=30)
REMOVED = "removed"  # the folder beside KEPT
END = ".age"


@dataclass(frozen=True)
class Copied:
    new: int
    removed: int  # not in the store anymore
    deleted: int  # not in it for longer than KEEP_REMOVED


def copy_photos(store: PhotoStore, folder: Path, public_key: str, now: datetime) -> Copied:
    """Copies what the folder doesn't have yet, so a night that failed is made up the next.

    A photo that left the store stays in the folder for another 30 days, in case that was a mistake.
    """
    if not folder.is_dir():
        raise BackupFailed(f"There is no folder {folder}.")
    deleted = _delete_old(folder, now)  # first, so that nothing below can stop it
    if not public_key:
        raise BackupFailed("BACKUP_PUBLIC_KEY is not set.")
    there, here = set(store.files(KEPT)), _copies(folder, KEPT)

    new = 0
    for name in sorted(there - here):
        if photo := store.read(name):  # it can be removed at any moment
            _encrypt(photo.body, public_key, folder / f"{name}{END}")
            new += 1

    gone = here - there
    for name in gone:
        file = folder / REMOVED / f"{name.removeprefix(f'{KEPT}/')}{END}"
        file.parent.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}{END}").replace(file)
        os.utime(file, (now.timestamp(), now.timestamp()))  # the 30 days start now
    return Copied(new, len(gone), deleted)


def _delete_old(folder: Path, now: datetime) -> int:
    old = [
        file
        for name in _copies(folder, REMOVED)
        if datetime.fromtimestamp((file := folder / f"{name}{END}").stat().st_mtime, UTC) < now - KEEP_REMOVED
    ]
    for file in [*old, *folder.rglob("*.part")]:  # those are from a run that was cut off
        file.unlink()
    # The folders are named after users, so an empty one would keep the number of a deleted account.
    for theirs in [*folder.glob(f"{KEPT}/*/"), *folder.glob(f"{REMOVED}/*/")]:
        if not any(theirs.iterdir()):
            theirs.rmdir()
    return len(old)


def restore_photos(folder: Path, store: PhotoStore, private_key: str) -> tuple[int, int]:
    """Puts back every photo that the store doesn't have, without the removed ones. Returns how many files it
    saved, and how many were there already."""
    here = _copies(folder, KEPT)
    if not here:
        raise BackupFailed(f"There is no folder {KEPT} with copies in {folder}.")
    missing = here - set(store.files(KEPT))
    for name in sorted(missing):
        store.save_photo(name, _decrypt(folder / f"{name}{END}", private_key))
    return len(missing), len(here) - len(missing)


def _copies(folder: Path, inside: str) -> Collection[str]:
    """What the copied files are called in the store."""
    files = (folder / inside).rglob(f"*{END}")
    return {file.relative_to(folder).as_posix().removesuffix(END) for file in files}


def _encrypt(body: bytes, public_key: str, file: Path) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    unfinished = file.with_suffix(".part")
    try:
        _age(["--encrypt", "--recipient", public_key, "--output", unfinished], body)
        unfinished.rename(file)
    finally:
        unfinished.unlink(missing_ok=True)


def _decrypt(file: Path, private_key: str) -> bytes:
    # The key goes in like typed text, because other programs can see a command's arguments.
    return _age(["--decrypt", "--identity", "-", file], f"{private_key}\n".encode())


def _age(options: list, text: bytes) -> bytes:
    done = subprocess.run(["age", *options], input=text, capture_output=True)
    if done.returncode:
        raise BackupFailed(f"age: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout
