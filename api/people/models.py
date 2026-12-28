"""People and teams.

db_index=False appears where another index already starts with that column, or where
nothing looks rows up by it. The free database holds 1 GB, so spare indexes cost space.
"""

from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models import F, Func, Q


class CategoryKind(models.TextChoices):
    SPORT = "sport"
    TCG = "tcg"


class Category(models.Model):
    """Baseball, football, pokemon ..."""

    id = models.SmallAutoField(primary_key=True)
    code = models.CharField()
    name = models.CharField()
    kind = models.CharField(choices=CategoryKind)

    class Meta:
        db_table = "category"
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(fields=["code"], name="category_code_key"),
            models.CheckConstraint(condition=Q(kind__in=CategoryKind.values), name="category_kind_check"),
        ]


class Person(models.Model):
    """One row per human being, across every set and sport."""

    display_name = models.CharField()
    birth_date = models.DateField(null=True, blank=True)
    # First and last pro season, used to rule out candidates.
    first_year = models.SmallIntegerField(null=True, blank=True)
    last_year = models.SmallIntegerField(null=True, blank=True)
    # Shown when names collide: "Athletics SS, b. 2002".
    disambiguation = models.CharField(null=True, blank=True)
    # Set when an admin merges a duplicate.
    merged_into = models.ForeignKey("self", models.PROTECT, null=True, blank=True)

    class Meta:
        db_table = "person"
        constraints = [
            models.CheckConstraint(condition=~Q(merged_into=F("id")), name="person_not_merged_into_self"),
        ]
        indexes = [
            GinIndex(OpClass(Func("display_name", function="norm"), name="gin_trgm_ops"), name="person_name_trgm"),
        ]


class PersonAlias(models.Model):
    """Every spelling we have confirmed for this person."""

    person = models.ForeignKey(Person, models.CASCADE, db_index=False)
    alias = models.CharField()

    class Meta:
        db_table = "person_alias"
        verbose_name_plural = "person aliases"
        constraints = [
            models.UniqueConstraint(fields=["person", "alias"], name="person_alias_key"),
        ]
        indexes = [models.Index(Func("alias", function="norm"), name="person_alias_norm")]


class PersonExternalId(models.Model):
    """A person's ID at an outside source.

    NatStat's player id differs by service, so 'natstat:mlb' and 'natstat:milb' are separate
    sources. Its player "code" is the MLB ID ('mlbam'), which is the same in both.
    """

    person = models.ForeignKey(Person, models.CASCADE, db_index=False)
    source = models.CharField()  # 'natstat:mlb', 'natstat:milb', 'mlbam', 'bbref', 'retro'
    external_id = models.CharField()
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "person_external_id"
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="person_external_id_key"),
            models.UniqueConstraint(fields=["person", "source"], name="person_external_id_one_per_source"),
        ]


class Franchise(models.Model):
    """A club through its whole history. The Expos and Nationals share one."""

    category = models.ForeignKey(Category, models.PROTECT, db_index=False)
    name = models.CharField()

    class Meta:
        db_table = "franchise"
        constraints = [
            models.UniqueConstraint(fields=["category", "name"], name="franchise_key"),
        ]


class FranchiseExternalId(models.Model):
    """Match teams on the source's id: NatStat calls team 45 both OAK and ATH."""

    franchise = models.ForeignKey(Franchise, models.CASCADE)
    source = models.CharField()
    external_id = models.CharField()

    class Meta:
        db_table = "franchise_external_id"
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="franchise_external_id_key"),
        ]


class Team(models.Model):
    """A team as it was named in a span of years."""

    franchise = models.ForeignKey(Franchise, models.PROTECT, db_index=False)
    name = models.CharField()
    first_year = models.SmallIntegerField()
    last_year = models.SmallIntegerField(null=True, blank=True)  # null = current

    class Meta:
        db_table = "team"
        constraints = [
            models.UniqueConstraint(fields=["franchise", "name", "first_year"], name="team_key"),
        ]


class PersonTeamSeason(models.Model):
    """Roster history: the evidence for matching names."""

    person = models.ForeignKey(Person, models.CASCADE, db_index=False)
    team = models.ForeignKey(Team, models.PROTECT, db_index=False)
    season = models.SmallIntegerField()

    class Meta:
        db_table = "person_team_season"
        constraints = [
            models.UniqueConstraint(fields=["person", "team", "season"], name="person_team_season_key"),
        ]
        indexes = [models.Index(fields=["team", "season"], name="person_team_season_team")]
