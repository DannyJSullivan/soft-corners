"""Every club whose games count, with Retrosheet's code for it and its names by year.

Two clubs can share a name, such as the Washington Senators of 1901 and of 1961. An admin finds a club by
typing its name, so only one of them has the plain name here and the others have their years with it.

The names and years come from Retrosheet's list of clubs, except that the Phillies of 1943 and 1944 keep
their official name.
"""

from collections.abc import Iterator

from people.ports import RETROSHEET_ID, Club, NamedYears

# How franchise_external_id writes that an ID is one of NatStat's MLB clubs.
NATSTAT = "natstat:mlb"

# MLB counts the Negro Leagues of 1920 to 1948. Retrosheet has only 46 games of the years before 1933.
NEGRO_LEAGUES = range(1933, 1949)

# (code, name, first year, last year), oldest first. None = still in use. The key is NatStat's ID.
_TODAY = {
    "37": (("BOS", "Boston Americans", 1901, 1907), ("BOS", "Boston Red Sox", 1908, None)),
    "39": (("TOR", "Toronto Blue Jays", 1977, None),),
    "40": (("DET", "Detroit Tigers", 1901, None),),
    "41": (
        ("CLE", "Cleveland Blues", 1901, 1901),
        ("CLE", "Cleveland Broncos", 1902, 1902),
        ("CLE", "Cleveland Naps", 1903, 1914),
        ("CLE", "Cleveland Indians", 1915, 2021),
        ("CLE", "Cleveland Guardians", 2022, None),
    ),
    "42": (
        ("MLA", "Milwaukee Brewers (1901)", 1901, 1901),
        ("SLA", "St. Louis Browns", 1902, 1953),
        ("BAL", "Baltimore Orioles", 1954, None),
    ),
    "43": (("SE1", "Seattle Pilots", 1969, 1969), ("MIL", "Milwaukee Brewers", 1970, None)),
    "44": (
        ("BLA", "Baltimore Orioles (1901-1902)", 1901, 1902),
        ("NYA", "New York Highlanders", 1903, 1912),
        ("NYA", "New York Yankees", 1913, None),
    ),
    "45": (
        ("PHA", "Philadelphia Athletics", 1901, 1954),
        ("KC1", "Kansas City Athletics", 1955, 1967),
        ("OAK", "Oakland Athletics", 1968, 2024),
        ("ATH", "Athletics", 2025, None),
    ),
    "46": (("CHA", "Chicago White Sox", 1901, None),),
    "47": (("WS2", "Washington Senators (1961-1971)", 1961, 1971), ("TEX", "Texas Rangers", 1972, None)),
    "48": (
        ("LAA", "Los Angeles Angels", 1961, 1964),
        ("CAL", "California Angels", 1965, 1996),
        ("ANA", "Anaheim Angels", 1997, 2004),
        ("ANA", "Los Angeles Angels", 2005, None),
    ),
    "49": (("SEA", "Seattle Mariners", 1977, None),),
    "50": (("KCA", "Kansas City Royals", 1969, None),),
    "51": (("WS1", "Washington Senators", 1901, 1960), ("MIN", "Minnesota Twins", 1961, None)),
    "52": (("PIT", "Pittsburgh Pirates", 1891, None),),
    "53": (("NYN", "New York Mets", 1962, None),),
    "55": (
        ("CHN", "Chicago Colts", 1890, 1897),
        ("CHN", "Chicago Orphans", 1898, 1902),
        ("CHN", "Chicago Cubs", 1903, None),
    ),
    "56": (("PHI", "Philadelphia Phillies", 1890, None),),
    "57": (
        ("SLN", "St. Louis Browns (1892-1898)", 1892, 1898),
        ("SLN", "St. Louis Perfectos", 1899, 1899),
        ("SLN", "St. Louis Cardinals", 1900, None),
    ),
    "58": (
        ("CIN", "Cincinnati Reds", 1890, 1953),
        ("CIN", "Cincinnati Redlegs", 1954, 1959),
        ("CIN", "Cincinnati Reds", 1960, None),
    ),
    "59": (
        ("BRO", "Brooklyn Bridegrooms", 1890, 1898),
        ("BRO", "Brooklyn Superbas", 1899, 1910),
        ("BRO", "Brooklyn Dodgers", 1911, 1912),
        ("BRO", "Brooklyn Superbas", 1913, 1913),
        ("BRO", "Brooklyn Robins", 1914, 1931),
        ("BRO", "Brooklyn Dodgers", 1932, 1957),
        ("LAN", "Los Angeles Dodgers", 1958, None),
    ),
    "60": (("NY1", "New York Giants", 1885, 1957), ("SFN", "San Francisco Giants", 1958, None)),
    "61": (("HOU", "Houston Colt .45s", 1962, 1964), ("HOU", "Houston Astros", 1965, None)),
    "62": (("SDN", "San Diego Padres", 1969, None),),
    "63": (
        ("BSN", "Boston Beaneaters", 1883, 1906),
        ("BSN", "Boston Doves", 1907, 1910),
        ("BSN", "Boston Rustlers", 1911, 1911),
        ("BSN", "Boston Braves", 1912, 1935),
        ("BSN", "Boston Bees", 1936, 1940),
        ("BSN", "Boston Braves", 1941, 1952),
        ("MLN", "Milwaukee Braves", 1953, 1965),
        ("ATL", "Atlanta Braves", 1966, None),
    ),
    "66": (("COL", "Colorado Rockies", 1993, None),),
    "67": (("TBA", "Tampa Bay Devil Rays", 1998, 2007), ("TBA", "Tampa Bay Rays", 2008, None)),
    "68": (("ARI", "Arizona Diamondbacks", 1998, None),),
    "72": (("MON", "Montreal Expos", 1969, 2004), ("WAS", "Washington Nationals", 2005, None)),
    "74": (("FLO", "Florida Marlins", 1993, 2011), ("MIA", "Miami Marlins", 2012, None)),
}

# National League clubs that ended in 1899, and the Federal League. Each is a club of its own.
_ENDED = (
    ("BLN", "Baltimore Orioles (1892-1899)", 1892, 1899),
    ("CL4", "Cleveland Spiders", 1889, 1899),
    ("LS3", "Louisville Colonels", 1892, 1899),
    ("WSN", "Washington Senators (1892-1899)", 1892, 1899),
    ("BLF", "Baltimore Terrapins", 1914, 1915),
    ("BRF", "Brooklyn Tip-Tops", 1914, 1915),
    ("BUF", "Buffalo Blues", 1914, 1915),
    ("CHF", "Chicago Whales", 1914, 1915),
    ("IND", "Indianapolis Hoosiers", 1914, 1914),
    ("KCF", "Kansas City Packers", 1914, 1915),
    ("NEW", "Newark Peppers", 1915, 1915),
    ("PTF", "Pittsburgh Rebels", 1914, 1915),
    ("SLF", "St. Louis Terriers", 1914, 1915),
)

# Clubs of the Negro Leagues that played between 1933 and 1948, each a club of its own. The years are those
# that Retrosheet has games of.
_NEGRO_LEAGUES = (
    ("AKR", "Akron Grays", 1933, 1933),
    ("ATN", "Atlanta Black Crackers", 1937, 1939),
    ("BIR", "Birmingham Black Barons", 1925, 1949),
    ("BLG", "Baltimore Elite Giants", 1938, 1949),
    ("BLS", "Baltimore Black Sox", 1924, 1934),
    ("BRG", "Brooklyn Royal Giants", 1924, 1937),
    ("BRN", "Brooklyn Eagles", 1935, 1935),
    ("CAG", "Chicago American Giants", 1913, 1949),
    ("CB2", "Columbus Blue Birds", 1933, 1933),
    ("CCB", "Cincinnati-Cleveland Buckeyes", 1942, 1942),
    ("CI1", "Cincinnati Tigers", 1936, 1937),
    ("CI2", "Cincinnati Clowns", 1942, 1943),
    ("CIA", "Cincinnati-Indianapolis Clowns", 1944, 1945),
    ("CUE", "Cuban Stars (East)", 1925, 1933),
    ("CUS", "Cuban Stars", 1933, 1937),
    ("CV8", "Cleveland Red Sox", 1934, 1934),
    ("CV9", "Cleveland Bears", 1939, 1940),
    ("CVB", "Cleveland Buckeyes", 1943, 1948),
    ("DI1", "Detroit-Indianapolis Stars", 1933, 1933),
    ("DT2", "Detroit Stars", 1937, 1937),
    ("HOM", "Homestead Grays", 1925, 1948),
    ("HSL", "Harrisburg-St. Louis Stars", 1943, 1943),
    ("IN6", "Indianapolis Athletics", 1937, 1937),
    ("IN7", "Indianapolis ABCs", 1938, 1938),
    ("IN8", "Indianapolis Crawfords", 1940, 1940),
    ("IN9", "Indianapolis Clowns", 1946, 1949),
    ("JAX", "Jacksonville Red Caps", 1937, 1942),
    ("KCM", "Kansas City Monarchs", 1920, 1949),
    ("MEM", "Memphis Red Sox", 1925, 1949),
    ("NSH", "Nashville Elite Giants", 1930, 1935),
    ("NW1", "Newark Dodgers", 1934, 1935),
    ("NW2", "Newark Eagles", 1936, 1948),
    ("NY5", "New York Black Yankees", 1932, 1948),
    ("NY6", "New York Cubans", 1935, 1949),
    ("PH5", "Philadelphia Stars", 1933, 1949),
    ("PH6", "Philadelphia Bacharach Giants", 1933, 1936),
    ("PTC", "Pittsburgh Crawfords", 1932, 1938),
    ("SNO", "St. Louis-New Orleans Stars", 1940, 1941),
    ("SSA", "St. Louis Stars", 1937, 1939),
    ("TLC", "Toledo Crawfords", 1939, 1939),
    ("WBS", "Washington Black Senators", 1938, 1938),
    ("WEG", "Washington Elite Giants", 1936, 1937),
)

# Teams in the files of those years that weren't a club of the Negro Leagues, such as all-star teams.
_NOT_CLUBS = {"ALM", "ASB", "BFA", "BIS", "CV7", "KCR", "NAS", "NNS", "PIR", "PRG", "SAS"}

# From this year on, every team that Retrosheet has is a major league club.
_ONLY_MAJORS = 1961


class RetrosheetError(Exception):
    """The files hold something that this code doesn't know."""


def clubs() -> Iterator[Club]:
    for natstat_id, rows in _TODAY.items():
        yield _club(rows, {NATSTAT: (natstat_id,)})
    for row in (*_ENDED, *_NEGRO_LEAGUES):
        yield _club((row,), {})


def team_name(code: str, season: int) -> str | None:
    """What a team was called in a season, or None when its games don't count."""
    if code in _NEGRO_LEAGUE_CODES and season not in NEGRO_LEAGUES:
        return None
    for name, first_year, last_year in _NAMES.get(code, ()):
        if first_year <= season <= (last_year or season):
            return name
    if code in _NAMES or season >= _ONLY_MAJORS or (season in NEGRO_LEAGUES and code not in _NOT_CLUBS):
        raise RetrosheetError(f"integrations/retrosheet/teams.py has no team {code} in {season}.")
    return None


def _club(rows: tuple, ids: dict) -> Club:
    codes = tuple(dict.fromkeys(code for code, *_ in rows))
    return Club(ids | {RETROSHEET_ID: codes}, tuple(NamedYears(*years) for _, *years in rows))


def _names() -> dict[str, list[tuple[str, int, int | None]]]:
    names = {}
    for rows in (*_TODAY.values(), _ENDED, _NEGRO_LEAGUES):
        for code, *years in rows:
            names.setdefault(code, []).append(tuple(years))
    return names


_NAMES = _names()
_NEGRO_LEAGUE_CODES = {code for code, *_ in _NEGRO_LEAGUES}
