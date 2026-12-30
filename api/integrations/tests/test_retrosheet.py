import csv
import io
from collections import defaultdict
from zipfile import ZipFile

import pytest

from integrations.retrosheet import seasons, teams
from stats.ports import RETROSHEET, StatRole

ABOUT = ["gid", "id", "team", "stattype", "date", "gametype"]


def zipped(folder, name, header, rows):
    text = io.StringIO()
    writer = csv.DictWriter(text, header, restval="")
    writer.writeheader()
    writer.writerows(rows)
    with ZipFile(folder / f"{name}.zip", "w") as archive:
        archive.writestr(f"{name}.csv", text.getvalue())


def row(columns, day, player="playt101", team="NYA", kind="value", game_type="regular", gid=None, **counts):
    """One row of a file, with a zero for every count that isn't given. None = nobody recorded it."""
    yes_or_no = {name: "" for name in seasons.YES_OR_NO}
    counts = dict.fromkeys(columns, 0 if kind == "value" else "") | yes_or_no | counts
    return {
        "gid": gid or f"{team}{day}", "id": player, "team": team, "stattype": kind, "date": day,
        "gametype": game_type,
    } | {column: "" if counts[name] is None else counts[name] for name, column in columns.items()}  # fmt: skip


def bat(day, *args, **counts):
    return row(seasons.BATTING, day, *args, **counts)


def pitch(day, *args, **counts):
    return row(seasons.PITCHING, day, *args, **counts)


@pytest.fixture
def read(tmp_path):
    """Reads files with these rows: {(season, player, team, role): line}. Another player keeps both
    files at the same seasons."""

    def read(batting=(), pitching=()):
        years = {line["date"][:4] for line in (*batting, *pitching)}
        batting = [*batting, *(bat(f"{year}1231", "other101", "CHN", AB=1) for year in years)]
        pitching = [*pitching, *(pitch(f"{year}1231", "other101", "CHN", OUTS=1) for year in years)]
        for name, columns, rows in (
            ("batting", seasons.BATTING, batting),
            ("pitching", seasons.PITCHING, pitching),
        ):
            # A stable sort, so an official row stays behind its value row.
            zipped(tmp_path, name, [*ABOUT, *columns.values()], sorted(rows, key=lambda line: line["date"]))
        return {
            (season, line.player_id, line.team_name, line.role.value): line
            for season, lines in seasons.seasons(tmp_path)
            for line in lines
            if line.player_id != "other101"
        }

    return read


def only(lines):
    [line] = lines.values()
    return line


def some(line):
    return {name: count for name, count in line.counts.items() if count}


# --- seasons ---------------------------------------------------------------------------


def test_games_are_added_up_by_season_team_and_role(read):
    lines = read(
        [
            bat("19980401", AB=4, H=2, HR=1),
            bat("19980402", AB=3, H=1),
            bat("19980801", team="HOU", AB=5),
            bat("19990401", AB=2),
        ],
        [pitch("19980401", OUTS=20, SO=9, GS=1, W=1), pitch("19980402", OUTS=3, SV=1)],
    )

    assert lines.keys() == {
        (1998, "playt101", "New York Yankees", "batting"),
        (1998, "playt101", "New York Yankees", "pitching"),
        (1998, "playt101", "Houston Astros", "batting"),
        (1999, "playt101", "New York Yankees", "batting"),
    }
    batting = lines[1998, "playt101", "New York Yankees", "batting"]
    assert (batting.games, some(batting), batting.partial) == (2, {"AB": 7, "H": 3, "HR": 1}, ())
    pitching = lines[1998, "playt101", "New York Yankees", "pitching"]
    assert (pitching.games, some(pitching)) == (2, {"OUTS": 23, "SO": 9, "GS": 1, "W": 1, "SV": 1})
    # A blank win or start means no, not that nobody knows.
    assert pitching.partial == ()


def test_the_official_record_wins_and_its_blanks_do_not(read):
    line = only(
        read(
            pitching=[
                pitch("19120401", OUTS=27, H=5, ER=2, W=1),
                pitch("19120401", kind="official", H=6, W=0),
                pitch("19120401", kind="lower", H=1),
                pitch("19120401", kind="upper", H=9),
            ]
        )
    )

    assert (line.games, some(line)) == (1, {"OUTS": 27, "H": 6, "ER": 2, "W": 1})


def test_an_official_row_of_someone_else_is_refused(read):
    with pytest.raises(teams.RetrosheetError, match="without its value row"):
        read([bat("19120401", AB=1), bat("19120401", "somee101", kind="official", AB=2)])


def test_tiebreakers_count_and_the_playoffs_do_not(read):
    games = ("regular", "playoff", "wildcard", "divisionseries", "lcs", "worldseries", "championship", "allstar",
             "exhibition")  # fmt: skip
    line = only(read([bat(f"1978100{n}", game_type=name, AB=1) for n, name in enumerate(games, 1)]))

    assert (line.games, some(line)) == (2, {"AB": 2})


def test_two_rows_in_one_game_are_one_game_played(read):
    line = only(read([bat("18990531", team="CL4", AB=3, H=1), bat("18990531", team="CL4", AB=1, H=1)]))

    assert (line.games, some(line)) == (1, {"AB": 4, "H": 2})


def test_a_game_without_at_bats_only_counts_as_played(read):
    unknown = bat("19430602", team="HOM", AB=None, H=3, SO=None)
    line = only(read([bat("19430601", team="HOM", AB=4, H=2), unknown]))

    assert (line.games, some(line), line.partial) == (2, {"AB": 4, "H": 2}, ())


def test_counts_that_some_games_lack_are_named(read):
    lines = read(
        [bat("19430601", team="HOM", AB=None, H=1)],
        [pitch("19430601", team="HOM", OUTS=27, ER=None), pitch("19430602", team="HOM", OUTS=9, ER=3, SO=None)],
    )

    pitching = lines[1943, "playt101", "Homestead Grays", "pitching"]
    assert (some(pitching), pitching.partial) == ({"OUTS": 36, "ER": 3}, ("ER", "SO"))


def test_when_no_game_has_at_bats_nothing_is_known(read):
    line = only(read([bat("19430601", team="HOM", AB=None, H=1)]))

    assert (line.games, some(line), line.partial) == (1, {}, tuple(seasons.BATTING))


def test_a_pitcher_who_never_batted_has_no_batting_line(read):
    lines = read(
        [bat("20200801", "pitch001"), bat("20200801", "runne001"), bat("20200801", "ohtas001", AB=1)],
        [pitch("20200801", "pitch001", OUTS=3), pitch("20200801", "ohtas001", OUTS=3)],
    )

    assert {(player, role) for _, player, _, role in lines} == {
        ("pitch001", "pitching"),
        ("runne001", "batting"),
        ("ohtas001", "batting"),
        ("ohtas001", "pitching"),
    }


def test_files_that_do_not_fit_together_are_refused(tmp_path):
    zipped(tmp_path, "batting", [*ABOUT, *seasons.BATTING.values()], [bat("19980401"), bat("19970401")])
    zipped(tmp_path, "pitching", [*ABOUT, *seasons.PITCHING.values()], [pitch("19980401"), pitch("19990401")])
    with pytest.raises(teams.RetrosheetError, match="1997 after 1998"):
        list(seasons.seasons(tmp_path))

    zipped(tmp_path, "batting", [*ABOUT, *seasons.BATTING.values()], [bat("19970401")])
    with pytest.raises(teams.RetrosheetError, match="1997 where the pitching file has 1998"):
        list(seasons.seasons(tmp_path))


def test_names(tmp_path):
    zipped(
        tmp_path, "allplayers", ["id", "last", "first", "team"],
        [{"id": "gibsj101", "last": "Gibson", "first": "Josh"}, {"id": "smith101", "last": "Smith"}],
    )  # fmt: skip

    assert seasons.names(tmp_path) == {"gibsj101": "Josh Gibson", "smith101": "Smith"}


def test_download_saves_every_file_that_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(seasons, "urlopen", lambda url, timeout: io.BytesIO(url.encode()))

    seasons.download(tmp_path)

    assert {file.name: file.read_text() for file in tmp_path.iterdir()} == {
        f"{name}.zip": f"https://www.retrosheet.org/downloads/{name}.zip"
        for name in ("allplayers", "batting", "pitching")
    }


def test_the_counts_are_those_that_the_stats_expect():
    assert set(seasons.BATTING) == set(RETROSHEET[StatRole.BATTING])
    assert set(seasons.PITCHING) == set(RETROSHEET[StatRole.PITCHING])


# --- teams -----------------------------------------------------------------------------


def test_a_name_belongs_to_one_club():
    """An admin finds a club by typing its name, and a name that two clubs share is refused."""
    owners = defaultdict(set)
    for number, club in enumerate(teams.clubs()):
        for years in club.names:
            owners["".join(filter(str.isalnum, years.name.lower()))].add(number)

    assert [name for name, numbers in owners.items() if len(numbers) > 1] == []


def test_every_club_of_today_is_linked_to_natstat():
    clubs = list(teams.clubs())
    linked = [club for club in clubs if teams.NATSTAT in club.ids]

    assert len(linked) == 30
    assert all((club in linked) == (club.names[-1].last_year is None) for club in clubs)
    codes = [code for club in clubs for code in club.ids["retro"]]
    assert len(codes) == len(set(codes))


def test_a_code_has_one_name_in_every_year_it_was_used():
    for rows in (*teams._TODAY.values(), *((row,) for row in teams._ENDED)):
        for (_, _, _, last), (_, _, first, _) in zip(rows, rows[1:], strict=False):
            assert first == last + 1, rows


@pytest.mark.parametrize(
    "code, season, name",
    [
        ("OAK", 2024, "Oakland Athletics"),
        ("ATH", 2025, "Athletics"),
        ("LAA", 1964, "Los Angeles Angels"),
        ("CAL", 1965, "California Angels"),
        ("BRO", 1913, "Brooklyn Superbas"),
        ("WS1", 1924, "Washington Senators"),
        ("WS2", 1965, "Washington Senators (1961-1971)"),
        ("HOM", 1932, None),
        ("HOM", 1933, "Homestead Grays"),
        ("KCM", 1948, "Kansas City Monarchs"),
        ("KCM", 1949, None),
        ("ASB", 1933, None),
        ("ASE", 1956, None),
    ],
)
def test_the_name_of_a_team_in_a_season(code, season, name):
    assert teams.team_name(code, season) == name


@pytest.mark.parametrize("code, season", [("XYZ", 2027), ("XYZ", 1940), ("OAK", 2025), ("BRO", 1958)])
def test_a_team_that_the_table_lacks_is_an_error(code, season):
    with pytest.raises(teams.RetrosheetError, match=f"no team {code} in {season}"):
        teams.team_name(code, season)
