import csv
import io
from datetime import date

from integrations.chadwick import register

COLUMNS = [
    "key_mlbam", "key_retro", "name_last", "name_first", "name_suffix", "birth_year", "birth_month",
    "birth_day", "pro_played_first", "pro_played_last", "mlb_played_first", "mlb_played_last",
]  # fmt: skip


def read(*rows):
    """Puts the rows in the first of the register's files, and leaves the others empty."""

    def open_file(url):
        text = io.StringIO()
        writer = csv.DictWriter(text, COLUMNS, restval="")
        writer.writeheader()
        if url.endswith("people-0.csv"):
            writer.writerows(rows)
        text.seek(0)
        return text

    return list(register.people(open_file))


def row(**values):
    return {"key_mlbam": "1", "name_first": "Test", "name_last": "Player", "pro_played_last": "2024"} | values


def test_a_person_is_read_whole():
    [person] = read(
        row(name_suffix="Jr.", key_retro="playt001", birth_year="2001", birth_month="2", birth_day="3",
            pro_played_first="2019")
    )  # fmt: skip

    assert (person.mlb_id, person.name, person.birth_date) == ("1", "Test Player Jr.", date(2001, 2, 3))
    assert (person.first_year, person.last_year, person.retrosheet_id) == (2019, 2024, "playt001")


def test_a_birth_date_missing_its_day_is_left_out():
    [person] = read(row(birth_year="1990"))

    assert person.birth_date is None


def test_only_people_who_can_be_matched_are_kept():
    kept = read(
        row(key_mlbam="1"),
        row(key_mlbam="2", pro_played_last="1950", mlb_played_first="1948", mlb_played_last="1950"),
        row(key_mlbam="3", pro_played_last="2004"),
        row(key_mlbam="4", pro_played_last=""),
        row(key_mlbam=""),
        row(key_mlbam="", key_retro="minor101"),
        row(key_mlbam="", mlb_played_first="1884"),
        row(key_mlbam="", key_retro="gibsj101", mlb_played_first="1930"),
    )

    assert [(person.mlb_id, person.retrosheet_id) for person in kept] == [
        ("1", None),
        ("2", None),
        (None, "gibsj101"),
    ]
