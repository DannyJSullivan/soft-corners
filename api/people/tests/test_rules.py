import pytest

from people.rules import Candidate, Confirmed, Evidence, People, is_likely, pick, roster_seasons, suggest

ADA, BEN, CY, OTHER_ADA = 1, 2, 3, 4


def candidates(name, team, names, rosters):
    return [(c.person_id, c.evidence) for c in People(names, rosters).candidates(name, team)]


def picked(name, team, names, rosters, confirmed=None):
    return pick(People(names, rosters).candidates(name, team), confirmed)


def test_this_year_and_the_year_before_prove_a_team():
    assert roster_seasons(2025) == (2024, 2025)


def test_one_person_with_the_name_on_the_team_is_linked():
    names = [(ADA, "ada example"), (OTHER_ADA, "ada example"), (BEN, "ben sample")]

    assert picked("ada example", "owls", names, [("owls", ADA), ("owls", BEN), ("otters", OTHER_ADA)]) == ADA


@pytest.mark.parametrize(
    "printed, team",
    [("j.t. o'example", "wind surge"), ("jt oexample", "windsurge"), ("j. t. o example", "wind-surge")],
)
def test_spaces_and_punctuation_do_not_matter(printed, team):
    assert picked(printed, team, [(ADA, "jt o'example")], [("windsurge", ADA)]) == ADA


def test_a_name_alone_is_never_enough():
    names = [(ADA, "ada example")]

    assert candidates("ada example", "owls", names, [("owls", BEN)]) == [(ADA, Evidence.OTHER_TEAM)]
    assert candidates("ada example", "owls", names, []) == [(ADA, Evidence.NO_ROSTER)]
    assert picked("ada example", "owls", names, [("owls", BEN)]) is None
    assert picked("ada example", "owls", names, []) is None
    assert picked("ada example", "", names, [("owls", ADA)]) is None


def test_two_people_with_the_name_on_the_team_go_to_review():
    names = [(ADA, "ada example"), (OTHER_ADA, "ada example")]

    assert picked("ada example", "owls", names, [("owls", ADA), ("owls", OTHER_ADA)]) is None


@pytest.mark.parametrize("printed, known", [("cy tester jr.", "cy tester"), ("cy tester", "cy tester iii")])
def test_a_different_suffix_goes_to_review(printed, known):
    names, rosters = [(CY, known)], [("owls", CY)]

    assert candidates(printed, "owls", names, rosters) == [(CY, Evidence.SUFFIX)]
    assert picked(printed, "owls", names, rosters) is None


def test_a_father_and_son_on_one_team_go_to_review():
    names = [(CY, "cy tester"), (BEN, "cy tester jr")]

    assert picked("cy tester", "owls", names, [("owls", CY), ("owls", BEN)]) is None
    # The son played somewhere else, so he can't be meant.
    assert picked("cy tester", "owls", names, [("owls", CY), ("larks", BEN)]) == CY


def test_a_misspelled_name_gets_suggestions_from_the_team_only():
    names = [(ADA, "jamie example"), (OTHER_ADA, "jaime example"), (BEN, "ben sample")]
    rosters = [("owls", ADA), ("owls", BEN), ("larks", OTHER_ADA)]

    assert candidates("jaimie example", "owls", names, rosters) == [(ADA, Evidence.SIMILAR)]
    assert picked("jaimie example", "owls", names, rosters) is None


def test_names_without_letters_match_nobody():
    assert candidates("-", "owls", [(ADA, "."), (BEN, "?")], [("owls", ADA)]) == []


def test_the_best_candidate_comes_first():
    names = [(ADA, "cy tester"), (BEN, "cy tester jr"), (CY, "cy tester")]

    assert candidates("cy tester", "owls", names, [("owls", CY)]) == [
        (CY, Evidence.TEAM),
        (ADA, Evidence.OTHER_TEAM),
        (BEN, Evidence.SUFFIX),
    ]


def test_an_answer_is_reused_until_the_rosters_show_someone_new():
    known = Candidate(ADA, Evidence.NO_ROSTER, on_team=False)
    offered = Candidate(BEN, Evidence.TEAM, on_team=True)
    new = Candidate(CY, Evidence.TEAM, on_team=True)
    confirmed = Confirmed(ADA, frozenset({ADA, BEN}))

    assert pick([known], confirmed) == ADA
    assert pick([offered, known], confirmed) == ADA
    assert pick([new, known], confirmed) is None


@pytest.mark.parametrize("evidence", [Evidence.OTHER_TEAM, Evidence.NO_ROSTER])
def test_the_only_person_with_the_name_is_suggested(evidence):
    assert suggest([Candidate(ADA, evidence, False)], "owls", {ADA}) == ADA
    # A celebrity can share a name with a player.
    assert suggest([Candidate(ADA, evidence, False)], "", {ADA}) is None


@pytest.mark.parametrize(
    ("seasons", "last_year", "likely"),
    [
        ([2024], 2024, True),
        ([2025], None, True),
        ([], 1957, True),  # retired
        ([2022, 2023], 2023, True),  # retired just before
        ([], 2024, False),  # still played then, so a roster should show it
        ([], None, False),
        ([2030], 2031, False),  # not on cards yet
    ],
)
def test_a_release_shows_who_played_then_or_had_retired(seasons, last_year, likely):
    assert is_likely(2025, seasons, last_year) is likely


@pytest.mark.parametrize(
    ("candidates", "likely"),
    [
        ([], {ADA}),
        ([Candidate(ADA, Evidence.OTHER_TEAM, False)], {BEN}),  # not someone it would show
        ([Candidate(ADA, Evidence.OTHER_TEAM, False), Candidate(OTHER_ADA, Evidence.OTHER_TEAM, False)], {ADA}),
        ([Candidate(ADA, Evidence.SUFFIX, False)], {ADA}),
        ([Candidate(ADA, Evidence.SIMILAR, True)], {ADA}),
        # On this team, but not linked: someone new appeared since an admin decided.
        ([Candidate(ADA, Evidence.TEAM, True)], {ADA}),
    ],
)
def test_nobody_is_suggested_when_it_is_less_certain(candidates, likely):
    assert suggest(candidates, "owls", likely) is None
