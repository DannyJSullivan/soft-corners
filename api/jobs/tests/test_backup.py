import subprocess
from datetime import UTC, datetime, timedelta

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from integrations.file_storage.r2 import StorageError
from jobs.backup import BackupFailed, _connection, delete_old, save_backup, send_missing

NOW = datetime(2026, 3, 1, 9, 30, tzinfo=UTC)


@pytest.fixture
def key(tmp_path):
    """A key pair made for one test."""
    file = tmp_path / "key.txt"
    subprocess.run(["age-keygen", "--output", file], check=True, capture_output=True)
    public = subprocess.run(["age-keygen", "-y", file], check=True, capture_output=True, text=True).stdout
    return file, public.strip()


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "backups"
    folder.mkdir()
    return folder


def files(folder):
    return sorted(file.name for file in folder.iterdir())


def opened(backup, private_key):
    """The backup as SQL."""
    dump = subprocess.run(["age", "--decrypt", "--identity", private_key, backup], capture_output=True, check=True)
    assert dump.stdout.startswith(b"PGDMP")
    return subprocess.run(["pg_restore", "--file=-"], input=dump.stdout, capture_output=True, check=True).stdout


class FakeBucket:
    def __init__(self, *names):
        self.saved = dict.fromkeys(names, b"old")
        self.broken = False

    def file_names(self):
        if self.broken:
            raise StorageError("R2 is not answering")
        return set(self.saved)

    def save(self, file):
        self.saved[file.name] = file.read_bytes()


@pytest.mark.django_db
def test_a_backup_can_be_opened_only_with_the_private_key(folder, key):
    private, public = key

    backup = save_backup(folder, public, connection.settings_dict, NOW, game_rows=True)

    assert files(folder) == ["soft-corners-2026-03-01-093000.dump.age"]
    assert backup.read_bytes().startswith(b"age-encryption.org/v1")
    sql = opened(backup, private)
    assert b"COPY public.person " in sql
    # Django's migrations saved this row, so the data is there and not only the tables.
    assert b"baseball\tBaseball\tsport" in sql


@pytest.mark.django_db
@pytest.mark.parametrize("game_rows", [True, False])
def test_game_rows_can_be_left_out(folder, key, game_rows):
    backup = save_backup(folder, key[1], connection.settings_dict, NOW, game_rows)

    sql = opened(backup, key[0])
    assert (b"COPY public.stat_line " in sql) is game_rows
    # The table itself is always there, and so are the season totals and the list of raw files.
    for part in (b"CREATE TABLE public.stat_line ", b"COPY public.stat_season ", b"COPY public.raw_file "):
        assert part in sql


def saved(folder, days):
    """A backup from this many days ago."""
    file = folder / f"soft-corners-{NOW - timedelta(days=days):%Y-%m-%d-%H%M%S}.dump.age"
    file.touch()
    return file.name


def test_only_backups_older_than_30_days_are_deleted(folder):
    kept = [saved(folder, 30), saved(folder, 29)]
    saved(folder, 31)
    (folder / "soft-corners-before-moving.dump.age").touch()
    (folder / "soft-corners-2026-02-27-093000.dump.part").touch()

    assert delete_old(folder, NOW) == 1
    assert files(folder) == [*kept, "soft-corners-before-moving.dump.age"]


def test_the_newest_backup_stays_however_old_it_is(folder):
    newest = saved(folder, 40)
    saved(folder, 41)
    (folder / "soft-corners-before-moving.dump.age").touch()

    assert delete_old(folder, NOW) == 1
    assert files(folder) == [newest, "soft-corners-before-moving.dump.age"]


@pytest.mark.django_db
def test_old_backups_are_deleted_even_when_the_new_one_fails(folder, settings):
    settings.BACKUP_PUBLIC_KEY = "age1notakey"
    for name in ("2020-01-01", "2020-01-02"):
        (folder / f"soft-corners-{name}-000000.dump.age").touch()

    with pytest.raises(CommandError, match="not saved"):
        call_command("backup", folder)

    assert files(folder) == ["soft-corners-2020-01-02-000000.dump.age"]


@pytest.mark.django_db
@pytest.mark.parametrize("broken", ["database", "key"])
def test_a_failed_backup_leaves_nothing_new_and_deletes_nothing(folder, key, broken):
    old = "soft-corners-2020-01-01-000000.dump.age"
    (folder / old).touch()
    database, public = connection.settings_dict, key[1]
    if broken == "database":
        database = database | {"NAME": "no_such_database"}
    else:
        public = "age1notakey"

    with pytest.raises(BackupFailed, match="not saved"):
        save_backup(folder, public, database, NOW, game_rows=True)

    assert files(folder) == [old]


def test_the_password_and_the_safety_settings_reach_pg_dump():
    database = {
        "HOST": "db.example",
        "PORT": 5432,
        "USER": "me",
        "PASSWORD": "secret",
        "NAME": "cards",
        "OPTIONS": {"sslmode": "require", "channel_binding": "require", "pool": True},
    }

    assert _connection(database) == {
        "PGHOST": "db.example",
        "PGPORT": "5432",
        "PGUSER": "me",
        "PGPASSWORD": "secret",
        "PGDATABASE": "cards",
        "PGSSLMODE": "require",
        "PGCHANNELBINDING": "require",
    }


@pytest.mark.django_db
def test_the_command_saves_a_backup_or_says_what_is_missing(folder, key, settings, capsys):
    settings.BACKUP_PUBLIC_KEY = ""
    with pytest.raises(CommandError, match="BACKUP_PUBLIC_KEY is not set"):
        call_command("backup", folder)

    settings.BACKUP_PUBLIC_KEY = key[1]
    with pytest.raises(CommandError, match="no folder"):
        call_command("backup", folder / "missing")

    call_command("backup", folder)
    shown = capsys.readouterr().out
    assert "Saved " in shown
    assert ", without game rows" in shown
    assert "Not sent to R2" in shown
    assert len(files(folder)) == 1


def test_only_backups_that_r2_lacks_are_sent_and_the_newest_goes_first(folder):
    monday, tuesday, wednesday = (f"soft-corners-2026-03-0{day}-093000.dump.age" for day in (2, 3, 4))
    for name in (monday, tuesday, wednesday, "soft-corners-2026-03-05-093000.dump.part", "notes.txt"):
        (folder / name).write_bytes(b"new")
    bucket = FakeBucket(monday)

    assert send_missing(folder, bucket) == [wednesday, tuesday]

    assert bucket.saved == {monday: b"old", tuesday: b"new", wednesday: b"new"}


@pytest.mark.django_db
def test_when_r2_fails_the_command_fails_and_the_next_one_catches_up(folder, key, settings, monkeypatch, capsys):
    bucket = FakeBucket()
    settings.BACKUP_PUBLIC_KEY = key[1]
    settings.R2_BACKUP_BUCKET = "backups"
    monkeypatch.setattr("jobs.management.commands.backup.Bucket", lambda *settings: bucket)
    monkeypatch.setattr("jobs.backup.NAME", "soft-corners-%Y-%m-%d-%H%M%S%f.dump.age")  # two in one second

    bucket.broken = True
    with pytest.raises(CommandError, match="R2 is not answering"):
        call_command("backup", folder)
    assert len(files(folder)) == 1

    bucket.broken = False
    call_command("backup", folder)
    assert len(files(folder)) == 2
    assert sorted(bucket.saved) == files(folder)
    assert "Sent to R2: " in capsys.readouterr().out


@pytest.mark.django_db
def test_an_incomplete_r2_setting_fails_after_the_copy_is_saved(folder, key, settings):
    settings.BACKUP_PUBLIC_KEY = key[1]
    settings.R2_BACKUP_BUCKET = "backups"
    settings.R2_BACKUP_SECRET = ""

    with pytest.raises(CommandError, match="R2 needs"):
        call_command("backup", folder)

    assert len(files(folder)) == 1
