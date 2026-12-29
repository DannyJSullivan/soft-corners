"""Plain calculations about stats."""

# In bytes. Neon refuses every write at 1 GB, also those of people's own cards, and we decide about
# paying at 800 MB. One more day of games and the season totals fit between these two.
MOST_STORED = 800_000_000
STOP_AT = 780_000_000
