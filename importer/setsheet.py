"""Read, write and check set sheets, the small text format used to import a release.

    release: 2025 Topps Pro Debut Baseball
    source: https://example.com/checklist

    ## Base Set | base | 200 cards
    parallels: X-Fractor, Gold Foil /50, FoilFractor /1
    PD-1 Nick Kurtz - Midland Rockhounds
    PD-2 Tai Peete - Modesto Nuts RC

    ## Dual Autographs | autograph | 11 cards | /25
    PDD-CA Kristian Campbell - Worcester Red Sox
    Franklin Arias - Salem Red Sox

A line without a card number adds another player to the card above it. "RC" at the
end of a line marks a rookie card. A parallel that exists for only some cards is
written "Gold /50 [only: 1; 2]" or "Gold /50 [except: 3]".
"""
import collections
import difflib
import re
from dataclasses import dataclass, field

KINDS = ("base", "insert", "variation", "autograph", "relic", "auto_relic")

CARD_NUMBER = re.compile(r"^#?((?:[A-Z0-9]+(?:-[A-Z0-9]+)+|[A-Z]{0,4}\d+[A-Za-z]?|NNO))\.?$")
PARALLEL = re.compile(r"^(?P<name>.*?)\s*(?:/(?P<run>\d+))?\s*(?:\[(?P<rule>only|except):\s*(?P<cards>.+)\])?$")
ROOKIE = re.compile(r"\s+\(?RC\)?$")


@dataclass
class Parallel:
    name: str
    run: int | None = None
    rule: str | None = None  # None, "only" or "except"
    cards: list[str] = field(default_factory=list)

    def applies_to(self, number: str) -> bool:
        return self.rule is None or (number in self.cards) == (self.rule == "only")

    def __str__(self):
        text = self.name + (f" /{self.run}" if self.run is not None else "")
        return text + (f" [{self.rule}: {'; '.join(self.cards)}]" if self.rule else "")


@dataclass
class Card:
    number: str
    people: list[tuple[str, str]] = field(default_factory=list)  # (player, team)
    rookie: bool = False


@dataclass
class CardSet:
    name: str
    kind: str
    stated_count: int | None = None
    run: int | None = None
    parallels: list[Parallel] = field(default_factory=list)
    cards: list[Card] = field(default_factory=list)


@dataclass
class Sheet:
    header: dict[str, str] = field(default_factory=dict)
    sets: list[CardSet] = field(default_factory=list)
    unread: list[tuple[int, str]] = field(default_factory=list)


def split_number(line: str) -> tuple[str | None, str]:
    """'PD-1 Nick Kurtz - Midland' -> ('PD-1', 'Nick Kurtz - Midland')."""
    first, _, rest = line.partition(" ")
    match = CARD_NUMBER.match(first)
    return (match[1], rest.strip()) if match and rest.strip() else (None, line)


def parse(text: str) -> Sheet:
    sheet, current = Sheet(), None
    for line_no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if line.startswith("## "):
            parts = [p.strip() for p in line[3:].split("|")]
            count = next((int(m[1]) for p in parts[2:] if (m := re.match(r"(\d+) cards?$", p))), None)
            run = next((int(p[1:]) for p in parts[2:] if re.match(r"/\d+$", p)), None)
            current = CardSet(parts[0], parts[1] if len(parts) > 1 else "", count, run)
            sheet.sets.append(current)
        elif current is None:
            key, _, value = line.partition(":")
            sheet.header[key.strip()] = value.strip()
        elif line.startswith("parallels:"):
            for item in line[len("parallels:"):].split(","):
                if item.strip():
                    m = PARALLEL.match(item.strip())
                    cards = [c.strip() for c in m["cards"].split(";")] if m["cards"] else []
                    current.parallels.append(Parallel(m["name"], int(m["run"]) if m["run"] else None, m["rule"], cards))
        else:
            number, rest = split_number(line)
            rookie = bool(ROOKIE.search(rest))
            player, dash, team = ROOKIE.sub("", rest).rpartition(" - ")
            if not dash or (number is None and not current.cards):
                sheet.unread.append((line_no, line))
                continue
            if number is not None:
                current.cards.append(Card(number))
            current.cards[-1].people.append((player.strip(), team.strip()))
            current.cards[-1].rookie |= rookie
    return sheet


def render(sheet: Sheet) -> str:
    out = [f"{k}: {v}" for k, v in sheet.header.items()]
    for s in sheet.sets:
        title = [s.name, s.kind]
        if s.stated_count is not None:
            title.append(f"{s.stated_count} cards")
        if s.run is not None:
            title.append(f"/{s.run}")
        out += ["", "## " + " | ".join(title)]
        if s.parallels:
            out.append("parallels: " + ", ".join(map(str, s.parallels)))
        for card in s.cards:
            for i, (player, team) in enumerate(card.people):
                line = f"{player} - {team}"
                if i == 0:
                    line = f"{card.number} {line}"
                if card.rookie and i == len(card.people) - 1:
                    line += " RC"
                out.append(line)
    return "\n".join(out) + "\n"


def _similar(names: set[str], cutoff: float) -> list[tuple[str, str]]:
    def key(s):
        return re.sub(r"[^a-z0-9]", "", s.lower())

    ordered = sorted(names)
    return [
        (a, b)
        for i, a in enumerate(ordered)
        for b in ordered[i + 1:]
        if key(a) == key(b) or difflib.SequenceMatcher(None, key(a), key(b)).ratio() >= cutoff
    ]


def check(sheet: Sheet) -> list[str]:
    """Problems a person should look at before the sheet is imported."""
    problems = [f'line {n}: cannot read "{line}"' for n, line in sheet.unread]
    for s in sheet.sets:
        if s.kind not in KINDS:
            problems.append(f'{s.name}: unknown kind "{s.kind}"')
        if s.stated_count is not None and s.stated_count != len(s.cards):
            problems.append(f"{s.name}: source says {s.stated_count} cards, found {len(s.cards)}")
        for number, n in collections.Counter(c.number for c in s.cards).items():
            if n > 1:
                problems.append(f"{s.name}: card {number} appears {n} times")
        for name, n in collections.Counter(p.name.lower() for p in s.parallels).items():
            if n > 1:
                problems.append(f"{s.name}: parallel {name} is listed {n} times")
        numbers = {c.number for c in s.cards}
        for p in s.parallels:
            if p.run == 0:
                problems.append(f"{s.name}: {p.name} has a print run of 0")
            for missing in sorted(set(p.cards) - numbers):
                problems.append(f"{s.name}: {p.name} names card {missing}, which is not in the set")
        if len({len(c.people) for c in s.cards}) > 1:
            problems.append(f"{s.name}: cards have different numbers of players")
        for card in s.cards:
            for player, team in card.people:
                if "/" in player:
                    problems.append(f"{s.name}: card {card.number} has several players on one line: {player}")
    for title, n in collections.Counter(s.name.lower() for s in sheet.sets).items():
        if n > 1:
            problems.append(f"set {title} appears {n} times")
    players = {p for s in sheet.sets for c in s.cards for p, _ in c.people}
    teams = {t for s in sheet.sets for c in s.cards for _, t in c.people}
    problems += [f"similar players: {a} / {b}" for a, b in _similar(players, 0.9)]
    problems += [f"similar teams: {a} / {b}" for a, b in _similar(teams, 0.93)]
    return problems
