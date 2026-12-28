import json

import checklist_tool as tool
import setsheet

PAGE = """
<html><head><title>x</title><style>.a{}</style></head><body>
<nav><ul><li>PD-9 Menu Item - Not A Card</li></ul></nav>
<h1>2025 Test Baseball Checklist</h1>
<h2>Base Set Checklist</h2>
<p>4 cards. Parallels: Gold &#8211; /50, Red /10 (1:24 packs), <strong>FoilFractor 1/1</strong></p>
<p>1 Aaron Judge &#8211; New York Yankees<br>2 Shohei Ohtani - Los Angeles Dodgers<br/>
3 Paul Skenes, Pittsburgh Pirates RC<br>4 Jos&eacute; Ram&iacute;rez - Cleveland Guardians</p>
<h2>Base Autographs Checklist</h2>
<p>2 cards. /99 or less.</p>
<ul><li>1 Aaron Judge - New York Yankees</li><li>3 Paul Skenes - Pittsburgh Pirates</li></ul>
<h2>Dual Autographs Checklist</h2><p>2 cards. /25</p>
<div>DA-JO Aaron Judge - New York Yankees<br>Shohei Ohtani - Los Angeles Dodgers</div>
<div>DA-SR Paul Skenes / Jose Ramirez - Pittsburgh Pirates / Cleveland Guardians</div>
<h2>Team Set Checklist</h2><h3>New York Yankees</h3><p>1 Aaron Judge - New York Yankees</p>
<script>var x = "5 Fake Player - Fake Team";</script>
</body></html>"""

FOUND = tool.sections(tool.page_lines(PAGE))


def answer(**changes):
    sections = {
        2: dict(action="set", name="Base Set", kind="base", stated_count=4, print_run=None, parallels=[
            {"name": "Gold", "print_run": 50}, {"name": "Red", "print_run": 10, "only": ["1", "2"]}, {"name": "FoilFractor", "print_run": 1}]),
        3: dict(action="set", name="Base Autographs", kind="autograph", stated_count=2, print_run=99, parallels=[]),
        4: dict(action="set", name="Dual Autographs", kind="autograph", stated_count=2, print_run=25, parallels=[]),
        6: dict(action="skip", reason="team list"),
    }
    for index, change in changes.items():
        sections[int(index[1:])] |= change
    return {"release": "2025 Test Baseball", "sections": [{"section": k, **v} for k, v in sections.items()]}


def test_reads_cards_and_ignores_menus_scripts_and_notes():
    assert {s.index: len(s.cards) for s in FOUND if s.cards} == {2: 4, 3: 2, 4: 2, 6: 1}
    base = FOUND[2].cards
    assert base[2].people == [("Paul Skenes", "Pittsburgh Pirates")] and base[2].rookie
    assert base[3].people == [("José Ramírez", "Cleveland Guardians")]


def test_reads_several_players_per_card():
    assert [[p for p, _ in c.people] for c in FOUND[4].cards] == [["Aaron Judge", "Shohei Ohtani"], ["Paul Skenes", "Jose Ramirez"]]


def test_good_answer_builds_a_sheet_that_reads_back_the_same():
    sheet, problems = tool.build(FOUND, answer())
    assert [len(s.cards) for s in sheet.sets] == [4, 2, 2]
    assert problems == ["similar players: Jose Ramirez / José Ramírez"]
    assert setsheet.parse(setsheet.render(sheet)) == sheet


def test_bad_answers_are_reported():
    def problems(**changes):
        return "\n".join(tool.build(FOUND, answer(**changes))[1])

    assert "in no set, starting with 1 Aaron Judge" not in problems(_3=dict(action="skip"))
    assert "in no set, starting with DA-JO" in problems(_4=dict(action="skip"))
    assert "source says 5 cards, found 4" in problems(_2=dict(stated_count=5))
    assert "never says /75" in problems(_3=dict(print_run=75))
    assert 'does not contain the words "Sapphire"' in problems(_3=dict(parallels=[{"name": "Sapphire", "print_run": None}]))
    assert "names card 9" in problems(_2=dict(parallels=[{"name": "Red", "print_run": 10, "only": ["9"]}]))
    missing = answer()
    missing["sections"].pop(1)
    assert "the answer leaves this section out" in "\n".join(tool.build(FOUND, missing)[1])


def test_answer_can_be_wrapped_in_chat_text():
    assert tool.read_answer("Here it is:\n```json\n" + json.dumps(answer()) + "\n```\nDone")["release"] == "2025 Test Baseball"


def test_pasted_text_works_too():
    found = tool.sections(tool.page_lines("Base Set Checklist\n2 cards. Gold /50\n1 Aaron Judge - New York Yankees\n2 Shohei Ohtani - Los Angeles Dodgers\nInsert Set\nI-1 Paul Skenes - Pittsburgh Pirates"))
    assert [len(s.cards) for s in found if s.cards] == [2, 1]
