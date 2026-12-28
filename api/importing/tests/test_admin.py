"""The import pages, with the settings of the admin site's own container."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext

from catalog.models import Release
from importing import services
from importing.models import BatchStatus, Decision, ImportBatch, ImportName, ImportTeam
from importing.tests.conftest import ANSWER, PAGE
from importing.tests.test_publishing import answer_all, ids
from people.models import Person, Team

pytestmark = [pytest.mark.django_db, pytest.mark.filterwarnings("ignore:No directory at")]

LIST = "/importing/importbatch/"
PASTED = {"category": "1", "source_name": "Example Site", "source_url": "https://example.com/x", "text": PAGE}
STEPS = ["label", "check", "sheet", "publish", "review/teams", "review/names", "review/linked-teams", "review/linked-names"]


@pytest.fixture
def browser(admin_site, rosters, client):
    client.force_login(get_user_model().objects.create_user("boss", "boss@example.com", role="admin"))
    return client


def url(batch, page):
    return f"{LIST}{batch.pk}/{page}/"


def text(response):
    return response.content.decode()


def test_from_a_pasted_page_to_the_catalog(browser):
    page = browser.post(f"{LIST}add/", PASTED, follow=True)
    batch = ImportBatch.objects.get()
    assert page.redirect_chain[-1][0] == url(batch, "label")
    assert "[2] 2025 Example Baseball Checklist &gt; Base Set Checklist" in text(page)

    page = browser.post(url(batch, "label"), {"answer": json.dumps(ANSWER)}, follow=True)
    assert page.redirect_chain[-1][0] == url(batch, "check")
    assert "<h1>2025 Example Baseball</h1>" in text(page)

    page = browser.post(url(batch, "match"), follow=True)
    assert page.redirect_chain[-1][0] == url(batch, "review/teams")

    owls = Team.objects.get(name="Springfield Owls")
    answers = {f"team-{pk}": "new" for pk in ids(ImportTeam, batch, decision=Decision.PENDING)}
    answers[f"team-{ids(ImportTeam, batch, printed_team='Springfeld Owls')[0]}"] = str(owls.pk)
    page = browser.post(url(batch, "review/teams"), answers, follow=True)
    assert page.redirect_chain[-1][0] == url(batch, "review/names")

    answers = {f"name-{pk}": "new" for pk in ids(ImportName, batch, decision=Decision.PENDING)}
    page = browser.post(url(batch, "review/names"), answers, follow=True)
    assert page.redirect_chain[-1][0] == url(batch, "publish")

    form = {"maker": "Example", "brand": "Example Brand", "released_on": "2025-05-01"}
    page = browser.post(url(batch, "publish"), form, follow=True)
    assert page.redirect_chain[-1][0] == url(batch, "check")
    assert "2025 Example Baseball is in the catalog." in text(page)
    assert str(Release.objects.get().released_on) == "2025-05-01"


def test_a_saved_page_can_be_uploaded(browser):
    file = SimpleUploadedFile("page.html", b"\xef\xbb\xbf" + PAGE.encode())
    browser.post(f"{LIST}add/", PASTED | {"text": "", "file": file})

    assert ImportBatch.objects.get().source_text == PAGE


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"text": ""}, "Paste the page or choose a file."),
        ({"file": SimpleUploadedFile("page.html", b"1 Ada")}, "Paste the page or choose a file, not both."),
        ({"text": "", "file": SimpleUploadedFile("page.html", b"\xff\xfe1")}, "The file is not UTF-8 text."),
        ({"text": "Nothing here"}, "No card lines were found"),
    ],
)
def test_a_page_that_cannot_be_used_says_why(browser, changes, why):
    page = browser.post(f"{LIST}add/", PASTED | changes)

    assert why in text(page) and "Example Site" in text(page)
    assert not ImportBatch.objects.exists()


def test_a_refused_label_stays_in_its_box(browser, batch):
    page = browser.post(url(batch, "label"), {"answer": "I can't <do> that"})

    assert "There is no JSON in the answer." in text(page)
    assert "I can&#x27;t &lt;do&gt; that" in text(page)


def test_only_a_suggested_name_is_picked_for_you(browser, batch):
    for part, picked in {"teams": 0, "names": 1, "linked-teams": 0, "linked-names": 0}.items():
        page = text(browser.get(url(batch, f"review/{part}")))
        assert 'type="radio"' in page and page.count("checked") == picked, part


def test_a_suggestion_is_picked_but_only_saved_when_you_agree(browser, rosters):
    sheet = "release: 2025 Example\n## A | base\n1 Ben Sample - ACL Owls\n2 Ada Example - FCL Owls\n3 Max New - ACL Owls"
    batch = services.save_sheet(sheet, "Example Site")
    services.match_names(batch.pk)
    names = {name.printed_name: name.pk for name in ImportName.objects.filter(batch=batch)}
    ben, ada, new = (f"name-{names[name]}" for name in ("Ben Sample", "Ada Example", "Max New"))
    people = {person.display_name: str(person.pk) for person in Person.objects.all()}

    page = text(browser.get(url(batch, "review/names")))
    assert page.index(new) < page.index("<h2>Suggested</h2>") < page.index(ben)
    assert page.count("<h2>Suggested</h2>") == 1 and page.count("checked") == 2
    assert f'name="{ben}" value="{people["Ben Sample"]}" checked' in page
    assert not ImportName.objects.exclude(decision=Decision.PENDING).exists()

    # Refused: "Decide later" stays picked too.
    answers = {ben: people["Ben Sample"], ada: "", new: "typed", f"{new}-typed": "999"}
    page = text(browser.post(url(batch, "review/names"), answers))
    assert f'name="{ada}" value="" checked' in page
    assert f'name="{ben}" value="{people["Ben Sample"]}" checked' in page

    page = browser.post(url(batch, "review/names"), {ben: people["Ben Sample"], ada: ""}, follow=True)
    assert "1 answer saved." in text(page)
    assert ImportName.objects.get(pk=names["Ada Example"]).decision == Decision.PENDING


def test_a_team_can_be_a_new_name_for_another(browser, batch):
    (acl,) = ids(ImportTeam, batch, printed_team="ACL Owls")

    page = text(browser.post(url(batch, "review/teams"), {f"team-{acl}": "renamed", f"team-{acl}-renamed": "Nobody"}))
    assert f'name="team-{acl}" value="renamed" checked' in page and 'value="Nobody"' in page

    browser.post(url(batch, "review/teams"), {f"team-{acl}-renamed": "Springfield Owls"})
    team = ImportTeam.objects.get(pk=acl).team
    assert (team.name, team.franchise.name) == ("ACL Owls", "Springfield Owls")


def test_a_team_can_be_an_old_name_for_another(browser, batch):
    (acl,) = ids(ImportTeam, batch, printed_team="ACL Owls")
    field = f"team-{acl}"

    # Refused, and what was typed stays.
    answer = {field: "old", f"{field}-old": "Springfield Owls", f"{field}-first": "1957", f"{field}-last": "19x"}
    page = text(browser.post(url(batch, "review/teams"), answer))
    assert "ACL Owls: type the first and last year it had this name" in page
    assert f'name="{field}" value="old" checked' in page
    assert all(f'name="{box}" value="{value}"' in page for box, value in answer.items() if box != field)
    # Typing counts without picking the choice.
    page = text(browser.post(url(batch, "review/teams"), {f"{field}-first": "1932"}))
    assert "ACL Owls: type another name of the club" in page

    browser.post(url(batch, "review/teams"), answer | {field: "old", f"{field}-first": "1932", f"{field}-last": "1957"})
    team = ImportTeam.objects.get(pk=acl).team
    assert (team.first_year, team.last_year, team.franchise.name) == (1932, 1957, "Springfield Owls")


def test_the_pages_say_no_team_and_which_set_varies(browser):
    sheet = "release: 2025 Example\n## A | base\n1 Ada Example - Springfield Owls\n2 [Guest] Ben Sample - no team"
    sheet += "\n## B | variation | varies A\n1 Ada Example - Springfield Owls"
    batch = services.save_sheet(sheet, "Example Site")
    services.match_names(batch.pk)

    page = text(browser.get(url(batch, "review/names")))
    assert "<legend>Ben Sample - no team</legend>" in page and "shows no team to check it against" in page
    assert "<h2>Suggested</h2>" not in page and "checked" not in page
    assert 'Variation <span class="quiet">of A</span>' in text(browser.get(url(batch, "check")))

    services.save_answers(batch.pk, {pk: services.Answer(new=True) for pk in ids(ImportName, batch, printed_team="")}, {})
    assert "<strong>Ben Sample - no team</strong>" in text(browser.get(url(batch, "review/linked-names")))


def test_a_sheet_that_is_already_saved_links_to_the_other_import(browser, batch):
    batch.refresh_from_db()
    other = services.save_page(PAGE, "Example Site", category_id=1)
    page = text(browser.post(url(other, "sheet"), {"sheet": batch.sheet}))
    assert "discard that one first" in page and f'href="{LIST}{batch.pk}/change/" target="_blank"' in page

    services.discard_import(batch.pk)
    page = browser.post(url(other, "sheet"), {"sheet": batch.sheet}, follow=True)
    assert "The sheet is saved" in text(page)


def test_a_refused_answer_saves_nothing_and_keeps_what_you_picked(browser, batch):
    first, second = ids(ImportName, batch, decision=Decision.PENDING)[:2]
    people = Person.objects.count()

    page = browser.post(
        url(batch, "review/names"),
        {f"name-{first}": "new", f"name-{second}": "typed", f"name-{second}-typed": "999"},
    )

    assert "there is no player with MLB ID 999" in text(page)
    assert f'name="name-{first}" value="new" checked' in text(page)
    assert f'name="name-{second}" value="typed" checked' in text(page) and 'value="999"' in text(page)
    assert Person.objects.count() == people


def test_a_typed_answer_counts_without_picking_it_and_an_empty_one_does_not(browser, batch):
    first, second = ids(ImportName, batch, decision=Decision.PENDING)[:2]

    page = browser.post(
        url(batch, "review/names"),
        {f"name-{first}-typed": " 2 ", f"name-{second}": "typed", f"name-{second}-typed": ""},
        follow=True,
    )

    assert "1 answer saved." in text(page)
    assert ImportName.objects.get(pk=first).person.display_name == "Ben Sample"
    assert ImportName.objects.get(pk=second).decision == Decision.PENDING


def test_a_link_can_be_changed_and_the_others_stay_as_they_are(browser, batch):
    ada = ImportName.objects.filter(batch=batch, printed_name="Ada Example").first()
    assert ada.decision == Decision.AUTO

    page = browser.post(url(batch, "review/linked-names"), {f"name-{ada.pk}": "new"}, follow=True)

    assert page.redirect_chain[-1][0] == url(batch, "review/linked-names")
    ada.refresh_from_db()
    assert ada.decision == Decision.CREATED
    assert not ImportName.objects.filter(batch=batch, decision=Decision.CONFIRMED).exists()


def test_a_problem_links_to_its_line_and_the_sheet_can_be_corrected(browser, batch):
    batch.refresh_from_db()
    wrong = batch.sheet.replace("Gold /50", "Gold /0")
    page = browser.post(url(batch, "sheet"), {"sheet": wrong}, follow=True)
    assert "Gold has a print run of 0" in text(page) and "sheet/?line=5" in text(page)

    page = browser.post(url(batch, "sheet"), {"sheet": batch.sheet}, follow=True)
    assert "Fix first" not in text(page)


def test_publishing_says_what_is_in_the_way(browser, batch):
    form = {"maker": "Example", "brand": "Example Brand"}

    page = browser.post(url(batch, "publish"), form)

    assert "6 names and teams still need a decision." in text(page) and "disabled" in text(page)
    assert not Release.objects.exists()


def test_an_error_while_publishing_saves_nothing(browser, batch, monkeypatch):
    answer_all(batch)

    def fail(*args):
        raise RuntimeError

    # The last thing it does, when every card is already written.
    monkeypatch.setattr(services, "_point_rows_at_cards", fail)
    browser.raise_request_exception = False
    page = browser.post(url(batch, "publish"), {"maker": "Example", "brand": "Example Brand"})

    assert page.status_code == 500
    assert not Release.objects.exists()
    assert ImportBatch.objects.get().status == BatchStatus.IN_REVIEW


@pytest.mark.parametrize("finish", ["publish", "discard"])
def test_a_finished_import_can_be_read_but_not_changed(browser, batch, finish):
    answer_all(batch)
    browser.post(url(batch, finish), {"maker": "Example", "brand": "Example Brand"})
    batch.refresh_from_db()
    assert batch.is_finished

    for step in STEPS:
        page = browser.get(url(batch, step))
        assert page.status_code == 200 and '<button class="button' not in text(page), step
        assert "Open one to change it" not in text(page), step
    page = browser.post(url(batch, "sheet"), {"sheet": batch.sheet + "9 Cy Tester - Owls"})
    assert f"Import {batch.pk} is already {batch.status}." in text(page)


def test_there_is_no_delete_and_only_a_form_can_discard(browser, batch):
    assert browser.post(url(batch, "delete"), {"post": "yes"}).status_code == 403
    assert browser.get(url(batch, "discard")).status_code == 405
    assert browser.get(url(batch, "match")).status_code == 405
    assert not ImportBatch.objects.get().is_finished


@pytest.mark.parametrize("page", ["", "add/", "999999/change/", "no/change/", "999999/check/"])
def test_the_list_opens_and_an_unknown_import_is_not_found(browser, batch, page):
    assert browser.get(LIST + page).status_code == (404 if "/change" in page or "/check" in page else 200)


def test_members_and_strangers_are_refused(admin_site, client, batch):
    pages = ["", "add/", *(f"{batch.pk}/{step}/" for step in [*STEPS, "change"])]
    actions = [f"{batch.pk}/{step}/" for step in [*STEPS, "match", "discard"]]

    def refused():
        sent = [client.get(LIST + page) for page in pages] + [client.post(LIST + page) for page in actions]
        return all(r.status_code == 302 and r.headers["Location"].startswith("/login/") for r in sent)

    assert refused()
    client.force_login(get_user_model().objects.create_user("member", "member@example.com"))
    assert refused()


def test_the_public_api_has_no_import_pages(client, batch):
    client.force_login(get_user_model().objects.create_user("boss", "boss@example.com", role="admin"))

    for page in (LIST, url(batch, "check"), f"/api{LIST}", "/api/importing/", "/api/imports/"):
        assert client.get(page).status_code == 404


def test_more_cards_do_not_mean_more_queries(browser):
    def queries(count, release):
        cards = "\n".join(f"{n} {release} Player{n} - {release} Club {n % 40}" for n in range(1, count + 1))
        batch = services.save_sheet(f"release: 2025 {release}\n## A | base\nparallels: Gold /5\n{cards}", "x")
        services.match_names(batch.pk)
        half = [ids(model, batch)[::2] for model in (ImportName, ImportTeam)]
        new = [{pk: services.Answer(new=True) for pk in rows} for rows in half]
        services.save_answers(batch.pk, *new)
        counts = {}
        for step in ["", *STEPS]:
            with CaptureQueriesContext(connection) as page:
                assert browser.get(url(batch, step) if step else LIST).status_code == 200
            counts[step] = len(page)
        return counts

    few = queries(6, "Few")
    assert queries(300, "Many") == few
    # Signing in takes two of these.
    assert max(few.values()) <= 9, few
