import io
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest
from django.core.management import CommandError, call_command

from jobs.backup import BackupFailed
from jobs.photos import Copied, copy_photos, restore_photos
from shared.errors import Unavailable

NOW = datetime(2026, 3, 1, 9, 30, tzinfo=UTC)
ONE, TWO = "photos/1/a.jpg", "photos/2/b-small.jpg"


@pytest.fixture(scope="module")
def key(tmp_path_factory):
    """A private and a public key."""
    file = tmp_path_factory.mktemp("key") / "key.txt"
    subprocess.run(["age-keygen", "--output", file], check=True, capture_output=True)
    public = subprocess.run(["age-keygen", "-y", file], check=True, capture_output=True, text=True).stdout
    return file.read_text().splitlines()[-1], public.strip()


@pytest.fixture
def full(store):
    store.put(ONE, b"first picture")
    store.put(TWO, b"second picture")
    store.put("incoming/1/c.jpg", b"not checked yet")
    return store


def files(folder):
    return sorted(file.relative_to(folder).as_posix() for file in folder.rglob("*") if file.is_file())


def test_new_photos_are_copied_once_and_encrypted(full, tmp_path, key):
    assert copy_photos(full, tmp_path, key[1], NOW) == Copied(2, 0, 0)
    assert files(tmp_path) == [f"{ONE}.age", f"{TWO}.age"]
    assert (tmp_path / f"{ONE}.age").read_bytes().startswith(b"age-encryption.org/v1")

    full.put("photos/1/d.jpg", b"third")
    assert copy_photos(full, tmp_path, key[1], NOW) == Copied(1, 0, 0)


def test_a_removed_photo_stays_for_30_days(full, tmp_path, key):
    copy_photos(full, tmp_path, key[1], NOW)
    full.delete([ONE])

    assert copy_photos(full, tmp_path, key[1], NOW) == Copied(0, 1, 0)
    assert files(tmp_path) == [f"{TWO}.age", "removed/1/a.jpg.age"]
    assert copy_photos(full, tmp_path, key[1], NOW + timedelta(days=30)) == Copied(0, 0, 0)
    assert copy_photos(full, tmp_path, key[1], NOW + timedelta(days=31)) == Copied(0, 0, 1)
    assert files(tmp_path) == [f"{TWO}.age"]


def test_copying_needs_no_database(settings, tmp_path):
    """The Pi gives this job none. call_command leaves out what a real run does first, so this is a real run."""
    env = os.environ | {"DATABASE_URL": "postgresql://unused", "R2_PHOTO_BUCKET": ""}
    command = [sys.executable, "manage.py", "backup_photos", tmp_path]

    run = subprocess.run(command, cwd=settings.BASE_DIR, env=env, capture_output=True, text=True)

    assert run.stderr.strip() == "CommandError: R2_PHOTO_BUCKET is not set."


@pytest.mark.parametrize("broken", ["key", "store"])
def test_old_copies_are_deleted_even_when_copying_fails(full, tmp_path, key, monkeypatch, broken):
    copy_photos(full, tmp_path, key[1], NOW)
    full.delete([ONE])
    copy_photos(full, tmp_path, key[1], NOW)
    (tmp_path / "photos/2/cut-off.jpg.part").touch()
    if broken == "store":

        def no_answer(folder):
            raise Unavailable("R2 is not answering")

        monkeypatch.setattr(full, "files", no_answer)

    with pytest.raises((BackupFailed, Unavailable)):
        copy_photos(full, tmp_path, "" if broken == "key" else key[1], NOW + timedelta(days=31))

    assert files(tmp_path) == [f"{TWO}.age"]
    # Nothing is left with the number of the user whose photo it was.
    assert not (tmp_path / "photos/1").exists() and not (tmp_path / "removed/1").exists()


def test_photos_can_be_put_back_with_the_private_key_only(full, tmp_path, key):
    copy_photos(full, tmp_path, key[1], NOW)
    full.delete([ONE])

    with pytest.raises(BackupFailed, match="age: "):
        restore_photos(tmp_path, full, "AGE-SECRET-KEY-1WRONG")
    assert ONE not in full.saved

    assert restore_photos(tmp_path, full, key[0]) == (1, 1)
    assert full.saved[ONE] == b"first picture"


def test_a_copy_that_fails_leaves_nothing_half_done(full, tmp_path, key):
    with pytest.raises(BackupFailed, match="age: "):
        copy_photos(full, tmp_path, "age1notakey", NOW)
    assert files(tmp_path) == []


def test_the_commands_say_what_is_wrong(full, tmp_path, key, settings, monkeypatch, capsys):
    settings.BACKUP_PUBLIC_KEY = ""
    with pytest.raises(CommandError, match="BACKUP_PUBLIC_KEY is not set"):
        call_command("backup_photos", tmp_path)
    settings.BACKUP_PUBLIC_KEY = key[1]
    with pytest.raises(CommandError, match="no folder"):
        call_command("backup_photos", tmp_path / "missing")
    with pytest.raises(CommandError, match="no folder photos"):
        monkeypatch.setattr("sys.stdin", io.StringIO(key[0]))
        call_command("restore_photos", tmp_path)

    call_command("backup_photos", tmp_path)
    assert "Copied 2 files. 0 left R2" in capsys.readouterr().out
    full.delete([ONE, TWO])
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{key[0]}\n"))
    call_command("restore_photos", tmp_path)
    assert "Put 2 files in" in capsys.readouterr().out

    def broken(folder):
        raise Unavailable("R2 is not answering")

    monkeypatch.setattr(full, "files", broken)
    with pytest.raises(CommandError, match="R2 is not answering"):
        call_command("backup_photos", tmp_path)
    monkeypatch.setattr("config.photos.photo_store", lambda: None)
    for command in ("backup_photos", "restore_photos"):
        with pytest.raises(CommandError, match="R2_PHOTO_BUCKET is not set"):
            call_command(command, tmp_path)


@pytest.mark.django_db
def test_tidying_photos(store, capsys):
    call_command("tidy_photos")
    assert "Deleted 0 photo files" in capsys.readouterr().out

    store.put(ONE, b"", NOW)
    with pytest.raises(CommandError, match="Nothing was deleted"):
        call_command("tidy_photos")
