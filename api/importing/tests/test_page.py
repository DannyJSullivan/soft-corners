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
        ('{"release": "x", "sections": [{"section": 2, "action": "keep"}]}', '"set", "parallel" or "skip"'),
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


# --- a page with titles, cards without a team, variations and team lists ---------------

BIG_PAGE = """<h1>2025 Example Baseball Checklist</h1>
<h2>Base Set Checklist</h2><p>7 cards. Parallels: Gold /2,025, Owls Day /67 (Owls only), Clear, Example Mega Confetti</p>
<p>1 Ada Example - Springfield Owls (Future Stars) RC<br>2 J.T. Sample - Rivertown Otters RC (Combo Card/Checklist)<br>
3 Ada Example/J.T. Sample/Cy Tester (League Leaders)<br>4 Team Card - Springfield Owls<br>
5 Cy Tester - Rivertown Otters<br>6 Dee Other - Springfield Owls<br>7 Nobody Known/Ada Example (League Leaders)</p>
<h2>Mirror Variations Checklist</h2><p>Features all 7 base cards.</p>
<h2>Legend Variations Checklist</h2><p>2 cards.</p><p>1 Old Timer - Springfield Owls<br>5 Cy Tester - Lakeside Larks</p>
<h2>Clear Variations Checklist</h2><p>2 cards. /10.</p><p>1 Ada Example - Springfield Owls<br>5 Cy Tester - Rivertown Otters</p>
<h2>Celebrity Autographs Checklist</h2><p>2 cards.</p><p>CA-AS A.J. Star<br>CA-DO Dee Other</p>
<h2>Example Mega Inserts Checklist</h2><p>1 cards.</p><p>EM-1 Fay Extra - Owls</p>
<h2>Gifts Checklist</h2><p>Example Redemption - Ada Example Jr.</p><p>2 Silver Packs</p><p>2025-26 Example Cards</p>
<h2>Springfield Owls Team List</h2>
<p>Base &amp; Mirror - Ada Example (1)</p><p>Base &amp; Mirror - Team Card (4)</p><p>2025 Example Autographs - Dee Other (CA-DO)</p>
<p>Base &amp; Mirror League Leaders - Ada Example/J.T. Sample/Cy Tester (3)</p><p>Mega - Fay Extra (EM-1)</p>
<p>Example Redemption - Ada Example Jr.</p>"""
BIG = page.sections(page.page_lines(BIG_PAGE))


def big_answer(**changes):
    sections = {
        2: dict(action="set", name="Base Set", kind="base", parallels=[
            dict(name="Gold", print_run=2025),
            dict(name="Owls Day", print_run=67, only_teams=["springfield owls"]),
            dict(name="Clear"),
            dict(name="Confetti", found_in=["Example Mega"]),
        ]),
        3: dict(action="set", name="Mirror", kind="variation", varies="Base Set", same_cards_as=2),
        4: dict(action="set", name="Legends", kind="variation", varies="Base Set", stated_count=2),
        5: dict(action="parallel", of="Base Set", name="Clear", print_run=10),
        6: dict(action="set", name="Celebrity Autographs", kind="autograph"),
        7: dict(action="skip", reason="from another release's boxes"),
    }  # fmt: skip
    for index, change in changes.items():
        sections[int(index[1:])] |= change
    return {"release": "2025 Example Baseball", "sections": [{"section": k, **v} for k, v in sections.items()]}


def test_a_title_is_read_apart_from_the_player_and_the_team():
    cards = {card.number: card for card in BIG[2].cards}

    assert {number: card.title for number, card in cards.items()} == {
        "1": "Future Stars", "2": "Combo Card/Checklist", "3": "League Leaders", "4": "Team Card", "5": "", "6": "",
        "7": "League Leaders",
    }  # fmt: skip
    assert cards["1"].rookie and cards["2"].rookie and not cards["3"].rookie
    assert cards["2"].people == [("J.T. Sample", "Rivertown Otters")]
    assert (cards["4"].people, cards["4"].team) == ([], "Springfield Owls")


def test_a_missing_team_is_filled_in_only_when_the_page_gives_one():
    cards = {card.number: card.people for card in BIG[2].cards}

    # Cy has two teams on the page, and nobody says where Nobody plays.
    assert cards["3"] == [("Ada Example", "Springfield Owls"), ("J.T. Sample", "Rivertown Otters"), ("Cy Tester", "?")]
    assert cards["7"] == [("Nobody Known", "?"), ("Ada Example", "Springfield Owls")]
    # No card in this section shows a team, although Dee has one elsewhere.
    assert [card.people for card in BIG[6].cards] == [[("A.J. Star", "")], [("Dee Other", "")]]


def test_gifts_and_team_lists_are_not_cards():
    assert not BIG[8].cards and not BIG[9].cards
    assert len(BIG[9].mentions) == 5


def test_a_second_player_line_that_only_looks_like_one_is_a_note():
    text = "Base Set\n1 Ada Example - Owls\nJ.T. Sample - Otters\nExample Redemption - Ada Example Jr."

    (section,) = [s for s in page.sections(page.page_lines(text)) if s.cards]

    assert section.cards[0].people == [("Ada Example", "Owls"), ("J.T. Sample", "Otters")]
    assert section.notes == ["Example Redemption - Ada Example Jr."]


@pytest.mark.parametrize(
    ("text", "mention"),
    [
        ("Base - EX-16 Ada Example - Owls", ("EX-16", "Ada Example")),
        ("1991 Example - Ada Example (T91-58)", ("T91-58", "Ada Example")),
        ("1 Ada Example - Owls (Future Stars)", None),
        ("1 Ada Example - Owls", None),
    ],
)
def test_a_line_that_repeats_a_card_is_told_apart_from_a_card(text, mention):
    assert page.read_mention(text) == mention


def test_the_answer_says_how_sections_depend_on_each_other():
    sheet, found = made(big_answer(), BIG)
    base, mirror, legends, _ = sheet.sets

    assert [card.number for card in mirror.cards] == [card.number for card in base.cards]
    assert (mirror.varies, legends.varies, base.varies) == ("Base Set", "Base Set", None)
    assert [str(parallel) for parallel in base.parallels] == [
        "Gold /2025",
        "Owls Day /67 [only: 1; 4; 6]",  # not the league leaders, who aren't all Owls
        "Clear /10 [only: 1; 5]",  # what its section lists, in place of the name in the list
        "Confetti [found in: Example Mega]",
    ]
    assert [problem.text for problem in found] == [
        "2025 Example Baseball Checklist > Example Mega Inserts Checklist: "
        "skipped, but 1 of its cards are in no set, starting with EM-1 Fay Extra"
    ]
    assert parse(render(sheet)) == sheet


def test_a_team_typed_over_a_question_mark_agrees_with_the_page():
    reply = page.read_answer(json.dumps(big_answer()))
    text = render(page.build(BIG, reply))
    before = page.compare(BIG, reply, parse(text))

    assert page.compare(BIG, reply, parse(text.replace("Cy Tester - ?", "Cy Tester - Lakeside Larks"))) == before
    wrong = page.compare(BIG, reply, parse(text.replace("4 [Team Card] - Springfield Owls", "4 [Team Card] - Larks", 1)))
    assert "Base Set: the page does not list 4 Team Card - Larks" in [problem.text for problem in wrong]


def test_a_card_is_looked_for_in_its_own_set_and_parallel():
    reply = page.read_answer(json.dumps(big_answer()))
    text = render(page.build(BIG, reply))

    def found(old, new):
        assert old in text
        return "\n".join(problem.text for problem in page.compare(BIG, reply, parse(text.replace(old, new, 1))))

    title = "2025 Example Baseball Checklist > "
    # Card 1 is in the other sets too.
    assert f"{title}Legend Variations Checklist: not in the sheet: 1" in found("1 Old Timer - Springfield Owls\n", "")
    assert f"{title}Clear Variations Checklist: not in Base Set Clear: 5" in found("[only: 1; 5]", "[only: 1]")
    assert "Base Set has no parallel called Clear" in found("Clear /10", "Glass /10")
    assert "card 5 is Cy Tester here, and Dee Other in Base Set" in found("5 Cy Tester", "5 Dee Other")
    assert "the sheet has no set called Legends" in found("## Legends", "## Old Legends")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (dict(_3={"same_cards_as": 5}), '"same_cards_as" is 5, which is not a set'),
        (dict(_3={"same_cards_as": 3}), '"same_cards_as" is 3, which is not a set'),
        (dict(_3={"same_cards_as": "2"}), "must be the number of a section"),
        (dict(_4={"same_cards_as": 2}), "Section 4 lists its own cards"),
        (dict(_4={"varies": "Base"}), '"varies" is "Base", which is not the name of a set'),
        (dict(_5={"of": "Base"}), '"of" is "Base", which is not the name of a set'),
        (dict(_5={"of": None}), 'Section 5 needs a "of"'),
        (dict(_6={"parallels": [{"name": "Red", "only_teams": ["Owls"]}]}), "Red: no card is of only Owls"),
        (dict(_6={"parallels": [{"name": "Red", "only_teams": ["Owls"], "only": [1]}]}), "use one of"),
        (dict(_6={"parallels": [{"name": "Red", "found_in": "Mega"}]}), '"found_in" must be a list of releases'),
        (dict(_2={"name": "Other", "parallels": []}), "which is not the name of a set"),
    ],
)
def test_an_answer_that_points_at_nothing_is_refused(change, reason):
    with pytest.raises(page.AnswerError, match=reason):
        made(big_answer(**change), BIG)


def test_the_same_cards_as_a_section_without_any_is_refused():
    reply = big_answer(_3={"same_cards_as": 8})
    reply["sections"].append({"section": 8, "action": "set", "name": "Gifts", "kind": "insert"})

    with pytest.raises(page.AnswerError, match="section 8 has no cards"):
        made(reply, BIG)


def test_the_page_says_what_belongs_to_each_set_and_its_parallels():
    notes = page.notes_by_set(BIG, page.read_answer(json.dumps(big_answer())))

    assert notes["Base Set"][1:] == ["Clear: 2 cards. /10."]
    assert notes["Mirror"] == ["Features all 7 base cards."]


def test_the_prompt_shows_the_last_of_many_parallels():
    parallels = "".join(f"<p>Color{n} Foil /{n} (1:12,345 Hobby; 1:12,345 Jumbo; 1:12,345 Mega; 1:12,345 Tin)</p>" for n in range(1, 81))
    found = page.sections(page.page_lines(f"<h2>Base Checklist</h2>{parallels}<p>1 Ada Example - Springfield Owls</p>"))

    assert "Color80 Foil /80" in page.outline(found)


def test_the_prompt_shows_titles_and_sections_without_cards():
    prompt = page.prompt(BIG, KINDS)

    assert "\n    1 [Future Stars] Ada Example - Springfield Owls" in prompt
    assert "\n    CA-AS A.J. Star - no team" in prompt
    assert "[3] 2025 Example Baseball Checklist > Mirror Variations Checklist\n  notes: Features all 7" in prompt
