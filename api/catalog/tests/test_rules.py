import pytest

from catalog.rules import SearchText, Term, card_name, closest_word, color_and_finish, plain_words, read_search


@pytest.mark.parametrize(
    ("parallel", "color", "finish"),
    [
        ("Gold", "Gold", None),
        ("Gold Rainbow Foil", "Gold", "Rainbow Foil"),
        ("Sandglitter Gold", "Gold", "Sandglitter"),
        ("Rose Gold Holo Foil", "Rose Gold", "Holo Foil"),
        ("Black (Gold Ink)", "Black", None),
        ("Green/Pink Polka Dots", "Green", "Polka Dots"),
        ("Golden Mirror", None, "Golden Mirror"),
        ("X-Fractor", None, "X-Fractor"),
    ],
)
def test_color_and_finish(parallel, color, finish):
    assert color_and_finish(parallel) == (color, finish)


def test_plain_words():
    assert plain_words("  J.T. O'Neill, AA-1 (Combo Card/Checklist) ") == "JT ONeill AA 1 Combo Card Checklist"
    assert plain_words("Acun\u0303a\0") == "Acu\u00f1a"  # an accent typed as its own character


def test_a_search_is_split_into_its_parts():
    assert read_search("2026 topps ohtani gold /50") == SearchText(
        terms=(Term("2026"), Term("topps"), Term("ohtani"), Term("gold", color="Gold")), print_run=50, years=(2026,)
    )


@pytest.mark.parametrize(
    ("text", "terms"),
    [
        ("series 1 ohtani", (Term("series 1"), Term("ohtani"))),
        ("ROSE GOLD gold", (Term("ROSE GOLD", color="Rose Gold"), Term("gold", color="Gold"))),
        ("rc auto", (Term("rc", flag="Rookie"), Term("auto", flag="Autograph"))),
        ("#AA-1", (Term("AA 1"),)),
        ("series", (Term("series"),)),
        (" & | ' ", ()),
        ("a a", (Term("a"),)),
    ],
)
def test_the_words_of_a_search(text, terms):
    assert read_search(text) == SearchText(terms=terms)


@pytest.mark.parametrize(("text", "run"), [("/50", 50), ("1/1", 1), ("#23/50", 50), ("50", None), ("a/50", None)])
def test_a_print_run_in_a_search(text, run):
    assert read_search(text).print_run == run


def test_a_long_search_is_cut_short():
    assert len(read_search(" ".join(map(str, range(50)))).terms) == 12


def test_a_misspelled_word():
    assert closest_word("ohtni", ["shohei", "ohtani"]) == "ohtani"
    assert closest_word("zzz", ["shohei", "ohtani"]) is None


def test_card_name():
    assert card_name(["Ada Example", "Ben Sample"], ["Owls"], "Leaders") == "Ada Example, Ben Sample"
    assert card_name([], ["Owls"], "Team Card") == "Owls"
