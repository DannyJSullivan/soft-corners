"""Player performance. Counts only: rates such as OPS and ERA are worked out when shown."""

from django.db import models
from django.db.models import F, Q

from people.models import Person, Team

# The kinds of raw files.
GAMES, PITCHES = "games", "pitches"


class RawFile(models.Model):
    """An original response from a data source, kept compressed in file storage.

    stat_line can be rebuilt from these without downloading again.
    """

    source = models.CharField()  # 'natstat'
    kind = models.CharField()  # GAMES or PITCHES
    source_key = models.CharField()  # what was asked for, such as 'mlb/2026-06-14'
    storage_key = models.CharField()  # where the file is in file storage
    sha256 = models.CharField()  # the same response fetched twice is stored once
    fetched_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)  # null = not all of it is in stat_line

    class Meta:
        db_table = "raw_file"
        constraints = [
            models.UniqueConstraint(fields=["source", "kind", "source_key", "sha256"], name="raw_file_key"),
        ]


class StatRole(models.TextChoices):
    BATTING = "batting"
    PITCHING = "pitching"


class StatLine(models.Model):
    """One player, one game, one role (a hitter who also pitches has two rows)."""

    person = models.ForeignKey(Person, models.PROTECT, db_index=False)
    source = models.CharField()  # 'natstat:mlb'
    game_id = models.CharField()
    played_on = models.DateField()
    level = models.CharField()  # 'MLB', 'AAA' ...
    team = models.ForeignKey(Team, models.PROTECT, null=True, blank=True, db_index=False)
    role = models.CharField(choices=StatRole)
    # NatStat's own game score, when the endpoint includes it.
    perf_score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    postseason = models.BooleanField(default=False)
    # Counts as numbers, by the names in ports.py. One that isn't there is zero, which saves a third of
    # the space, and null means nobody recorded it.
    stats = models.JSONField()
    # Counts from the pitch data, named by count_pitch in rules.py, also without zeros. null = not counted.
    # In a column of its own, because the box scores come from another answer and are saved again and again.
    swings = models.JSONField(null=True, blank=True)

    class Meta:
        db_table = "stat_line"
        constraints = [
            models.UniqueConstraint(fields=["source", "game_id", "person", "role"], name="stat_line_key"),
            models.CheckConstraint(condition=Q(role__in=StatRole.values), name="stat_line_role_check"),
        ]
        indexes = [models.Index(fields=["person", "-played_on"], name="stat_line_person_played_on")]


class StatSeason(models.Model):
    """One player, season, level, team and role, without the playoffs: what the player page shows."""

    person = models.ForeignKey(Person, models.PROTECT, db_index=False)
    # 'natstat' = added up from stat_line every night, 'retrosheet' = MLB seasons since 1895. A season can
    # have both, and get_seasons in queries.py says what counts then.
    source = models.CharField()
    season = models.SmallIntegerField()
    level = models.CharField()  # 'MLB', 'AAA', 'AA', 'A+', 'A', 'ROK'
    team = models.ForeignKey(Team, models.PROTECT, null=True, blank=True, db_index=False)
    role = models.CharField(choices=StatRole)
    games = models.IntegerField()
    # As in stat_line, with its swings among them. "partial" lists the counts that some of the games
    # lack, so those are too low.
    stats = models.JSONField()

    class Meta:
        db_table = "stat_season"
        constraints = [
            models.UniqueConstraint(
                fields=["person", "source", "season", "level", "team", "role"],
                nulls_distinct=False,
                name="stat_season_key",
            ),
            models.CheckConstraint(condition=Q(role__in=StatRole.values), name="stat_season_role_check"),
        ]


class PlayerSignal(models.Model):
    """Nightly result, with its inputs kept so it can be explained."""

    person = models.ForeignKey(Person, models.PROTECT, db_index=False)
    as_of = models.DateField()
    model_version = models.CharField()
    # Recent play against the player's own baseline.
    form_score = models.DecimalField(max_digits=6, decimal_places=3)
    # Recent card price move against the market.
    price_score = models.DecimalField(max_digits=6, decimal_places=3)
    signal = models.GeneratedField(
        expression=F("form_score") - F("price_score"),
        output_field=models.DecimalField(max_digits=6, decimal_places=3),
        db_persist=True,
    )
    inputs = models.JSONField()

    class Meta:
        db_table = "player_signal"
        constraints = [
            models.UniqueConstraint(fields=["person", "as_of", "model_version"], name="player_signal_key"),
        ]
