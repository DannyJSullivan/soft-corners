"""Plain calculations about stats."""

# In bytes. Neon refuses every write at 1 GB, also those of people's own cards, and we decide about
# paying at 800 MB. One more day of games and the season totals fit between these two.
MOST_STORED = 800_000_000
STOP_AT = 780_000_000

# The result codes of pitches that were swung at, bunts included. NatStat's own swung_at misses many.
CONTACT = frozenset("FXDEL")  # a foul, in play (an out, no out, or a run scored), and a foul bunt
MISSED = frozenset("SWTMO")  # as FanGraphs counts, a foul tip is a miss

# The strike zone on NatStat's map of pitch locations: left, right, top and bottom. NatStat's own zone is
# too big and off center. This box agrees with 92.5% of 132,266 calls on 12 days of 2026, and one box
# works for MLB and the minors.
ZONE = (85, 149, 148, 196)


def count_pitch(result: str, x: float, y: float) -> tuple[str, ...]:
    """What one pitch adds to, by the first letter Z in the zone or O outside it.

    ZP and OP are pitches, ZS and OS swings, and ZC and OC swings that touched the ball.
    """
    left, right, top, bottom = ZONE
    place = "Z" if left <= x <= right and top <= y <= bottom else "O"
    if result in CONTACT:
        return f"{place}P", f"{place}S", f"{place}C"
    return (f"{place}P", f"{place}S") if result in MISSED else (f"{place}P",)
