"""Read, write and check set sheets, the small text format used to import a release.

    release: 2025 Example Baseball
    source: https://example.com/checklist

    ## Base Set | base | 200 cards
    parallels: X-Fractor, Gold Foil /50, FoilFractor /1
    EX-1 Ada Example - Springfield Owls
    EX-2 Ben Sample - Rivertown Otters RC

    ## Dual Autographs | autograph | 11 cards | /25
    EXD-ES Ada Example - Springfield Owls
    Ben Sample - Rivertown Otters

A line without a card number adds another player to the card above it. "RC" at the
end of a line marks a rookie card, and "1st" or "Pro Debut" a card with that mark.
A parallel that exists for only some cards is written "Gold /50 [only: 1; 2]" or
"Gold /50 [except: 3]". One from another product's boxes ends with "[found in: Example Mega]".

    ## Example Variations | variation | 25 cards | varies Base Set
    12 [Team Card] - Springfield Owls
    13 [League Leaders] Ada Example - Springfield Owls
    Ben Sample - no team

A card's title is in brackets, and a card with one can leave out the player. "no team" means
the card shows none. "?" means nobody has said yet, which has to be fixed before publishing.
"""

import collections
import difflib
import re
from collections.abc import Collection, Iterable
from dataclasses import asdict, dataclass, field

from catalog.rules import BASE, MARKS, slug

CARD_NUMBER = re.compile(r"^#?((?:[A-Z0-9]+(?:-[A-Z0-9]+)+|[A-Z]{0,4}\d+[A-Za-z]?|NNO))\.?$")
PARALLEL = re.compile(
    r"^(?P<name>.*?)\s*(?:/(?P<run>\d+))?\s*(?:\[(?P<rule>only|except):\s*(?P<cards>[^\]]+)\])?"
    r"\s*(?:\[found in:\s*(?P<found_in>[^\]]+)\])?$"
)
TITLE = re.compile(r"^\[(?P<title>[^\[\]]+)\]\s*")
MARK = re.compile(rf"\s+\(?(?P<mark>RC|{'|'.join(MARKS)})(?: Bowman)?\)?$")
YEAR = re.compile(r"\b(?:18|19|20)\d\d\b")
SEASON = re.compile(r"\b(?:18|19|20)\d\d(?:-\d\d)?\b")
VARIATION = "variation"
VARIES = "varies "  # in a heading, before the name of the set it varies
NO_TEAM = "no team"  # how a sheet writes a team of ""
UNKNOWN_TEAM = "?"
SOME = 5  # how many card numbers a problem about many cards gives


@dataclass(frozen=True)
class Line:
    """One line of a sheet that isn't blank."""

    number: int
    raw: str
    # What the line says, ready to store as JSON. "type" is header, set, parallels, card or
    # person, which is another player on the card above. None = it can't be read.
    parsed: dict | None


@dataclass(frozen=True)
class Problem:
    """Something a person should look at before the sheet is published."""

    text: str
    line: int | None = None  # None when it isn't about one line
    must_fix: bool = field(default=False, compare=False)  # the catalog can't hold it

    def __str__(self):
        return f"line {self.line}: {self.text}" if self.line else self.text


# Where something was in the sheet. Two sheets that say the same thing are equal without it.
def _line_field():
    return field(default=None, compare=False)


@dataclass
class Parallel:
    name: str
    run: int | None = None
    rule: str | None = None  # None, "only" or "except"
    cards: list[str] = field(default_factory=list)
    found_in: list[str] = field(default_factory=list)  # the other products whose boxes have it

    def applies_to(self, number: str) -> bool:
        return self.rule is None or (number in self.cards) == (self.rule == "only")

    def __str__(self):
        text = self.name + (f" /{self.run}" if self.run is not None else "")
        text += f" [{self.rule}: {'; '.join(self.cards)}]" if self.rule else ""
        return text + (f" [found in: {'; '.join(self.found_in)}]" if self.found_in else "")


@dataclass
class Card:
    number: str
    people: list[tuple[str, str]] = field(default_factory=list)  # (player, team). "" = shown without a team
    rookie: bool = False
    marks: list[str] = field(default_factory=list)  # from MARKS in catalog/rules.py
    title: str = ""  # such as "League Leaders"
    team: str = ""  # only for a card that shows no player, such as a team card
    line: int | None = _line_field()

    @property
    def shown(self) -> list[tuple[str, str]]:
        """Each player with their team, or the team alone with "" for the player."""
        return self.people or [("", self.team)]

    @property
    def subjects(self) -> list[str]:
        """Who the card is about: its players, or its team when it shows no player."""
        return sorted(player or team for player, team in self.shown)


@dataclass
class CardSet:
    name: str
    kind: str
    stated_count: int | None = None
    run: int | None = None
    varies: str | None = None  # for a variation set, the name of the set it varies
    parallels: list[Parallel] = field(default_factory=list)
    cards: list[Card] = field(default_factory=list)
    line: int | None = _line_field()
    parallels_line: int | None = _line_field()

    @property
    def combinations(self) -> int:
        """Every card and parallel that exists, counting the regular version of each card."""
        return sum(1 + sum(p.applies_to(card.number) for p in self.parallels) for card in self.cards)


@dataclass
class Sheet:
    header: dict[str, str] = field(default_factory=dict)
    sets: list[CardSet] = field(default_factory=list)

    @property
    def release(self) -> str:
        return self.header.get("release", "")

    @property
    def year(self) -> int | None:
        """The year in the release's name: 2025 for "2025 Example Baseball" and for "2025-26 Example"."""
        year = YEAR.search(self.release)
        return int(year[0]) if year else None

    @property
    def season_label(self) -> str:
        """The season as the release's name writes it: "2025" or "2025-26"."""
        season = SEASON.search(self.release)
        return season[0] if season else ""

    @property
    def names(self) -> list[tuple[str, str]]:
        """Each player and team once, as printed. One whose team isn't known yet is left out."""
        people = (person for s in self.sets for card in s.cards for person in card.people)
        return list(dict.fromkeys(person for person in people if person[1] != UNKNOWN_TEAM))

    @property
    def teams(self) -> list[str]:
        """Each team once, as printed."""
        teams = (team for s in self.sets for card in s.cards for _, team in card.shown)
        return list(dict.fromkeys(team for team in teams if team not in ("", UNKNOWN_TEAM)))


def name_and_team(player: str, team: str) -> str:
    """'Ada Example - Springfield Owls', '- Springfield Owls' for a team card, or 'Ada Example - no team'."""
    return f"{player} - {team or NO_TEAM}".strip()


def split_number(line: str) -> tuple[str | None, str]:
    """'EX-1 Ada Example - Owls' -> ('EX-1', 'Ada Example - Owls')."""
    first, _, rest = line.partition(" ")
    match = CARD_NUMBER.match(first)
    return (match[1], rest.strip()) if match and rest.strip() else (None, line)


def split_marks(text: str) -> tuple[str, bool, list[str]]:
    """'Ada Example - Owls 1st RC' -> ('Ada Example - Owls', True, ['1st']). True = a rookie card."""
    found = set()
    while mark := MARK.search(text):
        found.add(mark["mark"])
        text = text[: mark.start()]
    return text, "RC" in found, [mark for mark in MARKS if mark in found]


def read_lines(text: str) -> list[Line]:
    lines, in_set, on_card = [], False, False
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("## "):
            parsed = _heading(line)
            in_set, on_card = True, False
        elif not in_set:
            key, _, value = line.partition(":")
            parsed = {"type": "header", "key": key.strip(), "value": value.strip()}
        elif line.startswith("parallels:"):
            parsed = _parallels(line)
        else:
            card_number, _ = split_number(line)
            parsed = _person(line, on_card)
            # The players under a card that can't be read don't belong to the card before it.
            on_card = parsed is not None or (on_card and card_number is None)
        lines.append(Line(number, raw, parsed))
    return lines


def _heading(line: str) -> dict:
    parts = [p.strip() for p in line[3:].split("|")]
    return {
        "type": "set",
        "name": parts[0],
        "kind": parts[1] if len(parts) > 1 else "",
        "stated_count": next((int(m[1]) for p in parts[2:] if (m := re.match(r"(\d+) cards?$", p))), None),
        "run": next((int(p[1:]) for p in parts[2:] if re.match(r"/\d+$", p)), None),
        "varies": next((p.removeprefix(VARIES).strip() for p in parts[2:] if p.startswith(VARIES)), None),
    }


def _parallels(line: str) -> dict:
    parallels = []
    for item in line.removeprefix("parallels:").split(","):
        if item.strip():
            m = PARALLEL.match(item.strip())
            cards, found_in = _items(m["cards"]), _items(m["found_in"])
            run = int(m["run"]) if m["run"] else None
            parallels.append(asdict(Parallel(m["name"], run, m["rule"], cards, found_in)))
    return {"type": "parallels", "parallels": parallels}


def _items(text: str | None) -> list[str]:
    return [item.strip() for item in (text or "").split(";") if item.strip()]


def _person(line: str, on_card: bool) -> dict | None:
    number, rest = split_number(line)
    rest, rookie, marks = split_marks(rest)
    title = TITLE.match(rest)
    # The space is for a line without a player, which starts with the dash.
    player, dash, team = f" {rest[title.end():] if title else rest}".rpartition(" - ")
    player, team = player.strip(), team.strip()
    if not dash or not team or not (player or title):
        return None
    person = {"player": player, "team": "" if team == NO_TEAM else team, "rookie": rookie, "marks": marks}
    if number is None:
        return {"type": "person", **person} if on_card and not title else None
    return {"type": "card", "number": number, "title": title["title"].strip() if title else "", **person}


def assemble(lines: Iterable[Line]) -> Sheet:
    """Puts the lines of a sheet back together, whether they were just read or saved earlier."""
    sheet = Sheet()
    for line in lines:
        if line.parsed is None:
            continue
        parsed = dict(line.parsed)
        kind = parsed.pop("type")
        if kind == "header":
            sheet.header[parsed["key"]] = parsed["value"]
        elif kind == "set":
            sheet.sets.append(CardSet(**parsed, line=line.number))
        elif kind == "parallels":
            sheet.sets[-1].parallels += [Parallel(**p) for p in parsed["parallels"]]
            sheet.sets[-1].parallels_line = line.number
        else:
            cards = sheet.sets[-1].cards
            if kind == "card":
                # Rows saved before step 8 have no title.
                cards.append(Card(parsed["number"], title=parsed.get("title", ""), line=line.number))
            if parsed["player"]:
                cards[-1].people.append((parsed["player"], parsed["team"]))
            else:
                cards[-1].team = parsed["team"]
            cards[-1].rookie |= parsed["rookie"]
            # Rows saved before step 7 have no marks.
            cards[-1].marks += [mark for mark in parsed.get("marks", []) if mark not in cards[-1].marks]
    return sheet


def parse(text: str) -> Sheet:
    return assemble(read_lines(text))


def render(sheet: Sheet) -> str:
    out = [f"{k}: {v}" for k, v in sheet.header.items()]
    for s in sheet.sets:
        title = [s.name, s.kind]
        if s.stated_count is not None:
            title.append(f"{s.stated_count} cards")
        if s.run is not None:
            title.append(f"/{s.run}")
        if s.varies:
            title.append(VARIES + s.varies)
        out += ["", "## " + " | ".join(title)]
        if s.parallels:
            out.append("parallels: " + ", ".join(map(str, s.parallels)))
        for card in s.cards:
            for i, (player, team) in enumerate(card.shown):
                line = name_and_team(player, team)
                if i == 0:
                    line = " ".join([card.number, *[f"[{card.title}]"] * bool(card.title), line])
                if i == len(card.shown) - 1:
                    line = " ".join([line, *card.marks, *["RC"] * card.rookie])
                out.append(line)
    return "\n".join(out) + "\n"


def check(lines: Collection[Line], kinds: Collection[str]) -> list[Problem]:
    """Everything the sheet itself shows to be wrong or unlikely. `kinds` are the allowed kinds of set."""
    sheet = assemble(lines)
    problems = must_fix(lines, kinds)
    by_name = {s.name: s for s in sheet.sets}
    for s in sheet.sets:
        problems += _look_at_set(s)
        if s.varies in by_name:
            problems += _look_at_variation(s, by_name[s.varies])
    players = {p for s in sheet.sets for c in s.cards for p, _ in c.people}
    problems += [Problem(f"similar players: {a} / {b}") for a, b in _similar(players, 0.9)]
    problems += [Problem(f"similar teams: {a} / {b}") for a, b in _similar(set(sheet.teams), 0.93)]
    return problems


def must_fix(lines: Collection[Line], kinds: Collection[str]) -> list[Problem]:
    """What has to change in the sheet before it can be published."""
    problems = [Problem("cannot be read", line.number, must_fix=True) for line in lines if line.parsed is None]
    sets = assemble(lines).sets
    for s in sets:
        problems += [Problem(f"{s.name}: {text}", line, must_fix=True) for text, line in _wrong_in_set(s, kinds)]
        problems += [Problem(f"{s.name}: {text}", s.line, must_fix=True) for text in _wrong_parent(s, sets)]
    # The catalog tells sets apart by their slugs.
    titles = collections.defaultdict(list)
    for s in sets:
        titles[slug(s.name)].append(s.name.lower())
    problems += [
        Problem(f"set {names[0]} appears {len(names)} times", must_fix=True)
        for names in titles.values()
        if len(names) > 1
    ]
    return problems


def _wrong_in_set(s: CardSet, kinds: Collection[str]) -> Iterable[tuple[str, int | None]]:
    if not slug(s.name):
        yield "the set has no name", s.line
    if s.kind not in kinds:
        yield f'unknown kind "{s.kind}"', s.line
    if s.run == 0:
        yield "the set has a print run of 0", s.line

    for name, n in collections.Counter(p.name.lower() for p in s.parallels).items():
        if n > 1:
            yield f"parallel {name} is listed {n} times", s.parallels_line
        if not name:
            yield "a parallel has no name", s.parallels_line
        if "[" in name:
            yield f'the brackets in "{name}" can\'t be read', s.parallels_line
        if name == BASE.lower():
            yield f"no parallel can be called {BASE}, because that is the regular card", s.parallels_line
    numbers = collections.Counter(c.number for c in s.cards)
    for p in s.parallels:
        if p.run == 0:
            yield f"{p.name} has a print run of 0", s.parallels_line
        for missing in sorted(set(p.cards) - set(numbers)):
            yield f"{p.name} names card {missing}, which is not in the set", s.parallels_line

    seen = set()
    for card in s.cards:
        if card.number in seen:
            yield f"card {card.number} appears {numbers[card.number]} times", card.line
        seen.add(card.number)
        for player, team in card.shown:
            if team == UNKNOWN_TEAM:
                who = f"the team of {player}" if player else "the team"
                yield f'card {card.number} doesn\'t say {who}. Write it, or "{NO_TEAM}"', card.line


def _wrong_parent(s: CardSet, sets: Collection[CardSet]) -> Iterable[str]:
    if s.kind != VARIATION:
        if s.varies:
            yield f"only a {VARIATION} set can vary another one"
    elif not s.varies:
        yield f'the sheet doesn\'t say which set it varies. Add "| {VARIES}Base Set" to its heading'
    else:
        parent = next((other for other in sets if other.name == s.varies), None)
        if parent is None:
            yield f"it varies {s.varies}, which is not in the sheet"
        elif parent.kind == VARIATION:
            yield f"it varies {s.varies}, which is a variation too"


def _look_at_set(s: CardSet) -> list[Problem]:
    problems = []
    if s.stated_count is not None and s.stated_count != len(s.cards):
        problems.append(Problem(f"{s.name}: source says {s.stated_count} cards, found {len(s.cards)}", s.line))
    # A card with a title, such as a team card or league leaders, is expected to differ.
    if len({len(c.people) for c in s.cards if not c.title}) > 1:
        problems.append(Problem(f"{s.name}: cards have different numbers of players", s.line))
    problems += [
        Problem(f"{s.name}: card {card.number} has several players on one line: {player}", card.line)
        for card in s.cards
        for player, _ in card.people
        if "/" in player
    ]
    return problems


def _look_at_variation(s: CardSet, parent: CardSet) -> list[Problem]:
    regular = {card.number: card.subjects for card in parent.cards}
    differ = [card.number for card in s.cards if card.subjects != regular.get(card.number)]
    if not differ:
        return []
    some = ", ".join(differ[:SOME]) + (" and more" if len(differ) > SOME else "")
    text = f"{len(differ)} of {len(s.cards)} cards aren't linked to a card in {parent.name}, because none there has the"
    return [Problem(f"{s.name}: {text} same number and player: {some}", s.line)]


def _similar(names: set[str], cutoff: float) -> list[tuple[str, str]]:
    def key(s):
        return re.sub(r"[^a-z0-9]", "", s.lower())

    ordered = sorted(names)
    return [
        (a, b)
        for i, a in enumerate(ordered)
        for b in ordered[i + 1 :]
        if key(a) == key(b) or difflib.SequenceMatcher(None, key(a), key(b)).ratio() >= cutoff
    ]
