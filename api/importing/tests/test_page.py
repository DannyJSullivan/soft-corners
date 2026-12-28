import json

import pytest

from importing.rules import page
from importing.rules.sheet import check, parse, read_lines, render

KINDS = ("base", "autograph")

# Made-up cards.
PAGE = """
<html><head><title>x</title><style>.a{}</style></head><body>
<nav><ul><li>EX-9 Menu Item - Not A Card</li></ul></nav>
<h1>2025 Example Baseball Checklist</h1>
<h2>Base Set Checklist</h2>
<p>4 cards. Parallels: Gold &#8211; /50, Red /10 (1:24 packs), <strong>FoilFractor 1/1</strong></p>
<p>1 Ada Example &#8211; Springfield Owls<br>2 Ben Sample - Rivertown Otters<br/>
3 Cy Tester, Lakeside Larks RC<br>4 Jos&eacute; Muestra - Hillview Herons</p>
<h2>Base Autographs Checklist</h2>
<p>2 cards. /99 or less.</p>
<ul><li>1 Ada Example - Springfield Owls</li><li>3 Cy Tester - Lakeside Larks</li></ul>
<h2>Dual Autographs Checklist</h2><p>2 cards. /25</p>
<div>DA-AB Ada Example - Springfield Owls<br>Ben Sample - Rivertown Otters</div>
<div>DA-CJ Cy Tester / Jose Muestra - Lakeside Larks / Hillview Herons</div>
<h2>Team Set Checklist</h2><h3>Springfield Owls</h3><p>1 Ada Example - Springfield Owls</p>
<script>var x = "5 Fake Player - Fake Team";</script>
</body></html>"""

FOUND = page.sections(page.page_lines(PAGE))


def answer(**changes):
    gold = {"name": "Gold", "print_run": 50}
    red = {"name": "Red", "print_run": 10, "only": ["1", "2"]}
    foil = {"name": "FoilFractor", "print_run": 1}
    sections = {
        2: dict(action="set", name="Base Set", kind="base", stated_count=4, print_run=None),
        3: dict(action="set", name="Base Autographs", kind="autograph", stated_count=2, print_run=99, parallels=[]),
        4: dict(action="set", name="Dual Autographs", kind="autograph", stated_count=2, print_run=25, parallels=[]),
        6: dict(action="skip", reason="team list"),
    }
    sections[2]["parallels"] = [gold, red, foil]
    for index, change in changes.items():
        sections[int(index[1:])] |= change
    return {"release": "2025 Example Baseball", "sections": [{"section": k, **v} for k, v in sections.items()]}


def problems(reply):
    return "\n".join(problem.text for problem in made(reply)[1])


def made(reply, found=FOUND, source=""):
    """The sheet an answer makes, and what doesn't agree with the page."""
    reply = page.read_answer(json.dumps(reply))
    sheet = page.build(found, reply, source)
    return sheet, page.compare(found, reply, parse(render(sheet)))


def test_reads_cards_and_ignores_menus_scripts_and_notes():
    assert {s.index: len(s.cards) for s in FOUND if s.cards} == {2: 4, 3: 2, 4: 2, 6: 1}
    base = FOUND[2].cards
    assert base[2].people == [("Cy Tester", "Lakeside Larks")] and base[2].rookie
    assert base[3].people == [("José Muestra", "Hillview Herons")]


def test_reads_several_players_per_card():
    assert [[p for p, _ in c.people] for c in FOUND[4].cards] == [
        ["Ada Example", "Ben Sample"],
        ["Cy Tester", "Jose Muestra"],
    ]


def test_the_prompt_shows_headings_and_samples_but_not_every_card():
    prompt = page.prompt(FOUND, KINDS)

    assert '"kind" is one of: base, autograph.' in prompt
    assert "2025 Example Baseball Checklist > Base Set Checklist\n  notes: 4 cards. Parallels: Gold" in prompt
    assert "4 card lines\n    1 Ada Example - Springfield Owls" in prompt
    assert "José Muestra" not in prompt


def test_good_answer_builds_a_sheet_that_reads_back_the_same():
    sheet, page_problems = made(answer(), source="https://example.com/checklist")

    assert sheet.header == {"release": "2025 Example Baseball", "source": "https://example.com/checklist"}
    assert [len(s.cards) for s in sheet.sets] == [4, 2, 2]
    assert page_problems == []
    assert parse(render(sheet)) == sheet
    assert [p.text for p in check(read_lines(render(sheet)), KINDS)] == [
        "similar players: Jose Muestra / José Muestra"
    ]


def test_an_answer_that_disagrees_with_the_page_is_reported():
    assert "in no set, starting with 1 Ada Example" not in problems(answer(_3=dict(action="skip")))
    assert "in no set, starting with DA-AB" in problems(answer(_4=dict(action="skip")))
    assert "never says /75" in problems(answer(_3=dict(print_run=75)))
    sapphire = [{"name": "Sapphire", "print_run": None}]
    assert 'does not contain the words "Sapphire"' in problems(answer(_3=dict(parallels=sapphire)))
    missing = answer()
    missing["sections"].pop(1)
    assert "the answer leaves this section out" in problems(missing)


def test_a_card_only_in_the_pages_team_list_is_reported():
    extra = PAGE.replace("<script>", "<p>Base - 7 Dee Missing - Owls</p><p>Base - 1 Ada Example - Owls</p><script>")

    _, found = made(answer(), page.sections(page.page_lines(extra)))

    assert [p.text for p in found] == ['the page also lists "Base - 7 Dee Missing - Owls", which is not in the sheet']


def test_answer_can_be_wrapped_in_chat_text():
    reply = "Here it is:\n```json\n" + json.dumps(answer()) + "\n```\nDone"

    assert page.read_answer(reply) == page.read_answer(json.dumps(answer()))


def test_pasted_text_works_too():
    text = """Base Set Checklist
2 cards. Gold /50
1 Ada Example - Springfield Owls
2 Ben Sample - Rivertown Otters
Insert Set
I-1 Cy Tester - Lakeside Larks"""

    assert [len(s.cards) for s in page.sections(page.page_lines(text)) if s.cards] == [2, 1]


@pytest.mark.parametrize(
    "reply, reason",
    [
        ("Sorry, I can't", "no JSON"),
        ('{"release": "x", "sections": [}', "can't be read"),
        ('{"release": "x"}', 'list of "sections"'),
        ('{"sections": []}', 'needs a "release"'),
        ('{"release": "x", "sections": [{"section": "2"}]}', "needs its number"),
        ('{"release": "x", "sections": [{"section": 2, "action": "keep"}]}', '"set" or "skip"'),
        ('{"release": "x", "sections": [{"section": 2, "action": "set", "kind": "base"}]}', 'Section 2 needs a "name"'),
    ],
)
def test_an_answer_with_the_wrong_shape_says_what_is_wrong(reply, reason):
    with pytest.raises(page.AnswerError, match=reason):
        page.read_answer(reply)


def test_card_numbers_written_as_numbers_are_accepted():
    sheet, _ = made(answer(_2={"parallels": [{"name": "Red", "print_run": 10, "only": [1, 2]}]}))

    assert sheet.sets[0].parallels[0].cards == ["1", "2"]


def test_a_sheet_changed_by_hand_is_compared_with_the_page_again():
    reply = page.read_answer(json.dumps(answer()))
    text = render(page.build(FOUND, reply)).replace("4 José Muestra - Hillview Herons\n", "")
    text = text.replace("1 Ada Example - Springfield Owls", "1 Ada Example - Springfield Owlz", 1)

    found = page.compare(FOUND, reply, parse(text))

    assert [(p.text, p.line) for p in found] == [
        ("Base Set: the page does not list 1 Ada Example - Springfield Owlz", 5),
        ("2025 Example Baseball Checklist > Base Set Checklist: not in the sheet: 4", None),
    ]
