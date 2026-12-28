import pytest

from importing.rules.sheet import Problem, assemble, check, parse, read_lines, render

KINDS = ("base", "autograph")

# Made-up cards. Base Set is 3 cards x (regular + Gold) plus Red on two of them and Blue on two: 10.
# Dual Autographs is 2 cards x (regular + Foil): 4.
SHEET = """\
release: 2025 Example Baseball
source: https://example.com/checklist

## Base Set | base | 3 cards
parallels: Gold Foil /50, Red /10 [only: EX-1; EX-3], Blue [except: EX-2]
EX-1 Ada Example - Springfield Owls
EX-2 Ben Sample - Rivertown Otters RC
EX-3 Cy Tester Jr. - Lake-Side Larks

## Dual Autographs | autograph | 2 cards | /25
parallels: Foil /1
EXD-1 Ada Example - Springfield Owls
Ben Sample - Rivertown Otters
EXD-2 Cy Tester Jr. - Lake-Side Larks
Ada Example - Springfield Owls RC
"""


def problems(text):
    return check(read_lines(text), KINDS)


def in_base_set(*lines):
    return problems("\n".join(["release: x", "## Base Set | base", *lines]))


def test_reads_every_part_of_a_sheet():
    sheet = parse(SHEET)
    base, duals = sheet.sets

    assert sheet.header == {"release": "2025 Example Baseball", "source": "https://example.com/checklist"}
    assert (base.name, base.kind, base.stated_count, base.run) == ("Base Set", "base", 3, None)
    assert (duals.name, duals.kind, duals.stated_count, duals.run) == ("Dual Autographs", "autograph", 2, 25)
    assert [(p.name, p.run, p.rule, p.cards) for p in base.parallels] == [
        ("Gold Foil", 50, None, []),
        ("Red", 10, "only", ["EX-1", "EX-3"]),
        ("Blue", None, "except", ["EX-2"]),
    ]
    assert [(c.number, c.rookie) for c in base.cards] == [("EX-1", False), ("EX-2", True), ("EX-3", False)]
    assert base.cards[2].people == [("Cy Tester Jr.", "Lake-Side Larks")]
    assert duals.cards[1].rookie
    assert duals.cards[1].people == [("Cy Tester Jr.", "Lake-Side Larks"), ("Ada Example", "Springfield Owls")]
    assert problems(SHEET) == []


def test_a_parallel_counts_only_for_the_cards_it_was_made_for():
    assert [s.combinations for s in parse(SHEET).sets] == [10, 4]


def test_a_sheet_reads_back_the_same_from_its_text_and_from_its_lines():
    assert render(parse(SHEET)) == SHEET
    assert assemble(read_lines(SHEET)) == parse(SHEET)


def test_lines_keep_their_place_and_their_exact_text():
    lines = read_lines("release: x\n\n## Base Set | base\n  1 Ada Example - Owls \n")

    assert [(line.number, line.raw) for line in lines] == [
        (1, "release: x"),
        (3, "## Base Set | base"),
        (4, "  1 Ada Example - Owls "),
    ]


def test_players_under_a_card_that_cannot_be_read_are_not_added_to_the_card_before_it():
    lines = read_lines("## Base Set | base\n1 Ada Example - Owls\n2 Home Run Leaders\nBen Sample - Otters\n3 Cy Tester - Larks")

    assert [line.number for line in lines if line.parsed is None] == [3, 4]
    assert [len(card.people) for card in assemble(lines).sets[0].cards] == [1, 1]


@pytest.mark.parametrize(
    "lines, expected",
    [
        (["Ada Example - Owls"], Problem("cannot be read", 3)),
        (["parallels: Gold /0", "1 Ada Example - Owls"], Problem("Base Set: Gold has a print run of 0", 3)),
        (
            ["parallels: Gold /5, gold /10", "1 Ada Example - Owls"],
            Problem("Base Set: parallel gold is listed 2 times", 3),
        ),
        (
            ["parallels: Red [only: 9]", "1 Ada Example - Owls"],
            Problem("Base Set: Red names card 9, which is not in the set", 3),
        ),
        (["1 Ada Example - Owls", "1 Ben Sample - Otters"], Problem("Base Set: card 1 appears 2 times", 4)),
        (
            ["1 Ada Example - Owls", "Ben Sample - Otters", "2 Cy Tester - Larks"],
            Problem("Base Set: cards have different numbers of players", 2),
        ),
        (
            ["1 Ada Example/Ben Sample - Owls"],
            Problem("Base Set: card 1 has several players on one line: Ada Example/Ben Sample", 3),
        ),
        (
            ["1 Jamie Example - Owls", "2 Jaime Example - Owls"],
            Problem("similar players: Jaime Example / Jamie Example"),
        ),
        (
            ["1 Ada Example - Springfield Owls", "2 Ben Sample - Springfeld Owls"],
            Problem("similar teams: Springfeld Owls / Springfield Owls"),
        ),
    ],
)
def test_each_problem_is_found_once_on_its_line(lines, expected):
    assert in_base_set(*lines) == [expected]


def test_problems_with_a_heading():
    found = problems("## Base Set | shiny | 2 cards\n1 Ada Example - Owls\n## base set | base\n1 Ada Example - Owls")

    assert found == [
        Problem('Base Set: unknown kind "shiny"', 1),
        Problem("set base set appears 2 times"),
        Problem("Base Set: source says 2 cards, found 1", 1),
    ]


@pytest.mark.parametrize(
    "release, year",
    [("2025 Example Baseball", 2025), ("Example 1952", 1952), ("2025-26 Example", 2025), ("Example 12345", None)],
)
def test_the_year_comes_from_the_release_name(release, year):
    assert parse(f"release: {release}").year == year
    assert parse("source: x 2025").year is None


def test_marks_at_the_end_of_a_line():
    text = "## Base Set | base\n1 Ada Example - Owls 1st RC\n2 Ben Sample - Otters (Pro Debut)\n3 Cy Tester - Larks 1st Bowman\n"

    cards = parse(text).sets[0].cards

    assert [(c.people[0][1], c.rookie, c.marks) for c in cards] == [
        ("Owls", True, ["1st"]),
        ("Otters", False, ["Pro Debut"]),
        ("Larks", False, ["1st"]),
    ]
    assert parse(render(parse(text))) == parse(text)


@pytest.mark.parametrize(
    "text",
    [
        "## Base Set | base | /0\n1 Ada Example - Owls",
        "## Base Set | shiny\n1 Ada Example - Owls",
        "## Base Set | base\nparallels: Base /50\n1 Ada Example - Owls",
        "## Base Set | base\nparallels: /50\n1 Ada Example - Owls",
        "## Base-Set | base\n1 Ada Example - Owls\n## Base Set | base\n1 Ada Example - Owls",
    ],
)
def test_what_the_catalog_cannot_hold_must_be_fixed(text):
    assert [problem.must_fix for problem in problems(text)] == [True]


def test_a_variation_set_cannot_be_published_yet():
    found = check(read_lines("## Vars | variation\n1 Ada Example - Owls"), ("variation",))

    assert [(problem.line, problem.must_fix) for problem in found] == [(1, True)]


def test_the_season_is_written_as_the_release_writes_it():
    assert parse("release: 2025-26 Example").season_label == "2025-26"
    assert parse("release: 2025 Example").season_label == "2025"
