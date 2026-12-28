import pytest
from django.apps import apps
from django.db import connection
from django.test.utils import CaptureQueriesContext

from importing.models import BatchStatus, Decision, ImportBatch, ImportName, ImportRow
from importing.queries import batch_summary
from importing.services import ImportRefused, save_sheet
from importing.tests.test_sheet import SHEET

pytestmark = pytest.mark.django_db


def test_saves_every_line_and_each_name_once():
    batch = save_sheet(SHEET, "Example Site")

    batch.refresh_from_db()
    assert (batch.source_name, batch.source_url) == ("Example Site", "https://example.com/checklist")
    assert (batch.sheet, batch.source_text) == (SHEET, "")
    assert (batch.status, batch.release, batch.problems) == (BatchStatus.PARSED, None, [])

    rows = ImportRow.objects.filter(batch=batch)
    assert {row.line_no: row.raw for row in rows} == {
        number: line for number, line in enumerate(SHEET.splitlines(), 1) if line
    }
    assert rows.get(line_no=7).parsed == {
        "type": "card",
        "number": "EX-2",
        "title": "",
        "player": "Ben Sample",
        "team": "Rivertown Otters",
        "rookie": True,
        "marks": [],
    }

    names = ImportName.objects.filter(batch=batch).order_by("pk")
    assert list(names.values_list("printed_name", "printed_team", "decision", "candidates")) == [
        ("Ada Example", "Springfield Owls", Decision.PENDING, []),
        ("Ben Sample", "Rivertown Otters", Decision.PENDING, []),
        ("Cy Tester Jr.", "Lake-Side Larks", Decision.PENDING, []),
    ]


def test_the_summary_is_counted_from_the_saved_rows():
    batch = save_sheet(SHEET, "Example Site")

    summary = batch_summary(batch.pk)
    assert (summary.lines, len(summary.sets), summary.cards, summary.combinations) == (13, 2, 5, 14)
    assert (summary.names, summary.problems) == (3, [])

    ImportRow.objects.get(batch=batch, line_no=8).delete()
    assert batch_summary(batch.pk).cards == 4


def test_a_problem_is_saved_on_its_line_and_the_rest_on_the_batch():
    text = "\n".join(
        [
            "## Base Set | base | 9 cards",
            "parallels: Gold /0, Gold",
            "1 Jamie Example - Owls",
            "2 Jaime Example - Owls",
            "Home Run Leaders",
        ]
    )

    batch = save_sheet(text, "Example Site")

    rows = ImportRow.objects.filter(batch=batch, problem__isnull=False)
    assert dict(rows.values_list("line_no", "problem")) == {
        1: "Base Set: source says 9 cards, found 2",
        2: "Base Set: parallel gold is listed 2 times\nBase Set: Gold has a print run of 0",
        5: "cannot be read",
    }
    assert ImportRow.objects.get(batch=batch, line_no=5).parsed is None
    assert batch.problems == ["similar players: Jaime Example / Jamie Example"]
    summary = batch_summary(batch.pk)
    assert [str(problem) for problem in summary.must_fix] == [
        "line 5: cannot be read",
        "line 2: Base Set: parallel gold is listed 2 times",
        "line 2: Base Set: Gold has a print run of 0",
    ]
    assert [str(problem) for problem in summary.to_check] == [
        *batch.problems,
        "line 1: Base Set: source says 9 cards, found 2",
    ]


def test_every_kind_the_catalog_knows_is_accepted():
    batch = save_sheet("## Patches | auto_relic\n1 Ada Example - Owls", "Example Site")

    assert batch_summary(batch.pk).problems == []


def test_the_same_sheet_is_refused_the_second_time():
    batch = save_sheet(SHEET, "Example Site")

    with pytest.raises(ImportRefused, match=f"already saved, as import {batch.pk}"):
        save_sheet(SHEET, "Another Site")

    assert (ImportBatch.objects.count(), ImportRow.objects.count()) == (1, 13)


@pytest.mark.parametrize("text", ["", "release: x", "<html>not a sheet</html>", "## Base Set | base\nnothing"])
def test_a_sheet_without_cards_is_refused(text):
    with pytest.raises(ImportRefused, match="no cards"):
        save_sheet(text, "Example Site")

    assert not ImportBatch.objects.exists()


def test_nothing_is_saved_when_part_of_it_fails(monkeypatch):
    def fail(*args, **options):
        raise RuntimeError

    monkeypatch.setattr(ImportName.objects, "bulk_create", fail)

    with pytest.raises(RuntimeError):
        save_sheet(SHEET, "Example Site")

    assert not ImportBatch.objects.exists()
    assert not ImportRow.objects.exists()


def test_the_catalog_and_people_are_not_touched():
    def rows():
        models = [*apps.get_app_config("catalog").get_models(), *apps.get_app_config("people").get_models()]
        return {model: list(model.objects.order_by("pk").values()) for model in models}

    before = rows()

    save_sheet(SHEET, "Example Site")

    assert rows() == before


def test_more_cards_do_not_mean_more_queries():
    def queries(cards):
        lines = [f"{n} Player Number{n} - Club {n % 7}" for n in range(1, cards + 1)]
        with CaptureQueriesContext(connection) as saving:
            batch = save_sheet("\n".join(["## Base Set | base", *lines]), "Example Site")
        with CaptureQueriesContext(connection) as reading:
            batch_summary(batch.pk)
        return len(saving), len(reading)

    few, many = queries(5), queries(200)
    assert few == many
    assert few[1] == 3
