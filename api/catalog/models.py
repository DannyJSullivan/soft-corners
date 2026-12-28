"""Releases, sets, cards and parallels.

Three foreign keys here span two columns, which Django models can't express. They are plain
SQL at the end of the first migration, and the fields they cover say db_constraint=False.
people/models.py explains db_index=False.
"""

from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from django.db.models import F, Q

from catalog.rules import MARKS
from people.models import Category, Person, Team


class Manufacturer(models.Model):
    name = models.CharField()

    class Meta:
        db_table = "manufacturer"
        constraints = [models.UniqueConstraint(fields=["name"], name="manufacturer_name_key")]


class ReleaseStatus(models.TextChoices):
    DRAFT = "draft"
    PUBLISHED = "published"


class Release(models.Model):
    """A product: "2026 Topps Series 1 Baseball"."""

    key = models.CharField()  # stable slug: 2026-topps-series-1-baseball
    category = models.ForeignKey(Category, models.PROTECT)
    manufacturer = models.ForeignKey(Manufacturer, models.PROTECT)
    brand = models.CharField()
    name = models.CharField()
    year = models.SmallIntegerField()
    season_label = models.CharField()  # "2026", or "2025-26" for basketball and hockey
    released_on = models.DateField(null=True, blank=True)
    status = models.CharField(choices=ReleaseStatus, default=ReleaseStatus.DRAFT)

    class Meta:
        db_table = "release"
        constraints = [
            models.UniqueConstraint(fields=["key"], name="release_key_key"),
            models.CheckConstraint(condition=Q(status__in=ReleaseStatus.values), name="release_status_check"),
        ]


class SetKind(models.TextChoices):
    BASE = "base"
    INSERT = "insert"
    VARIATION = "variation"
    AUTOGRAPH = "autograph"
    RELIC = "relic"
    AUTO_RELIC = "auto_relic"


class CardSet(models.Model):
    """One checklist inside a release: base, insert, autograph ..."""

    release = models.ForeignKey(Release, models.CASCADE, db_index=False)
    key = models.CharField()
    name = models.CharField()
    kind = models.CharField(choices=SetKind)
    # A variation set points at the set it varies.
    parent_set = models.ForeignKey("self", models.RESTRICT, null=True, blank=True)

    class Meta:
        db_table = "card_set"
        constraints = [
            models.UniqueConstraint(fields=["release", "key"], name="card_set_key"),
            models.CheckConstraint(condition=Q(kind__in=SetKind.values), name="card_set_kind_check"),
            models.CheckConstraint(
                condition=~Q(kind=SetKind.VARIATION) | Q(parent_set__isnull=False),
                name="card_set_variation_has_parent",
            ),
        ]


class Card(models.Model):
    """One design with one number. A variation is its own card."""

    set = models.ForeignKey(CardSet, models.CASCADE, db_index=False)
    number = models.CharField()  # text: "150", "T91-22", "CPA-SO", "NNO"
    number_sort = models.IntegerField(null=True, blank=True)
    title = models.CharField(null=True, blank=True)  # "NL Home Run Leaders"; null for plain player cards
    variation_label = models.CharField(default="", blank=True)  # "" = the regular card
    variation_of_card = models.ForeignKey("self", models.RESTRICT, null=True, blank=True, db_index=False)
    is_rookie = models.BooleanField(default=False)
    # From MARKS in rules.py. Many checklists leave them out, so an empty list can mean nobody said.
    marks = ArrayField(models.CharField(), default=list, blank=True)
    has_autograph = models.BooleanField(default=False)
    has_relic = models.BooleanField(default=False)
    attributes = models.JSONField(default=dict, blank=True)  # the long tail, and TCG fields later

    class Meta:
        db_table = "card"
        constraints = [
            models.UniqueConstraint(fields=["set", "number", "variation_label"], name="card_key"),
            models.UniqueConstraint(fields=["id", "set"], name="card_id_set_key"),
            models.CheckConstraint(
                condition=~Q(variation_of_card=F("id")), name="card_not_variation_of_self"
            ),
            models.CheckConstraint(condition=Q(marks__contained_by=list(MARKS)), name="card_marks_check"),
        ]
        indexes = [
            models.Index(
                fields=["variation_of_card"],
                condition=Q(variation_of_card__isnull=False),
                name="card_variation_of",
            ),
        ]


class CardPerson(models.Model):
    """Zero, one or many people on a card."""

    card = models.ForeignKey(Card, models.CASCADE, db_index=False)
    position = models.SmallIntegerField()  # order printed on the card
    person = models.ForeignKey(Person, models.PROTECT)
    printed_name = models.CharField()  # exactly as the checklist had it
    signed = models.BooleanField(default=False)

    class Meta:
        db_table = "card_person"
        verbose_name_plural = "card people"
        constraints = [
            models.UniqueConstraint(fields=["card", "position"], name="card_person_position_key"),
            models.UniqueConstraint(fields=["card", "person"], name="card_person_key"),
        ]


class CardTeam(models.Model):
    """Zero, one or many teams on a card."""

    card = models.ForeignKey(Card, models.CASCADE, db_index=False)
    team = models.ForeignKey(Team, models.PROTECT)
    # Which player it goes with; null on a team card. The migration's SQL makes sure
    # that player is on the card, so deleting them is refused through card_person.
    person = models.ForeignKey(
        Person, models.DO_NOTHING, null=True, blank=True, db_index=False, db_constraint=False
    )

    class Meta:
        db_table = "card_team"
        constraints = [
            models.UniqueConstraint(
                fields=["card", "team", "person"], nulls_distinct=False, name="card_team_key"
            ),
        ]


class Parallel(models.Model):
    """A finish, defined once per set. "Base" is a row too."""

    set = models.ForeignKey(CardSet, models.CASCADE, db_index=False)
    name = models.CharField()  # "Gold Rainbow Foil"
    finish = models.CharField(null=True, blank=True)  # "Rainbow Foil": groups the family
    color = models.CharField(null=True, blank=True)  # "Gold": lets you search a color in any set
    print_run = models.IntegerField(null=True, blank=True)  # null = not numbered
    found_in = ArrayField(models.CharField(), default=list, blank=True)  # hobby, jumbo
    is_base = models.BooleanField(default=False)
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = "parallel"
        constraints = [
            models.UniqueConstraint(fields=["set", "name"], name="parallel_key"),
            models.UniqueConstraint(fields=["id", "set"], name="parallel_id_set_key"),
            models.UniqueConstraint(
                fields=["set"], condition=Q(is_base=True), name="one_base_parallel_per_set"
            ),
            models.CheckConstraint(condition=Q(print_run__gt=0), name="parallel_print_run_check"),
        ]


class CardVariant(models.Model):
    """Card x parallel: the thing you own, price and list."""

    # Both of these also carry the set, so the database refuses a parallel from another set.
    card = models.ForeignKey(Card, models.CASCADE, db_index=False, db_constraint=False)
    parallel = models.ForeignKey(Parallel, models.RESTRICT, db_constraint=False)
    set = models.ForeignKey(CardSet, models.DO_NOTHING, db_index=False, db_constraint=False)
    print_run = models.IntegerField(null=True, blank=True)  # only when it differs from the parallel's

    class Meta:
        db_table = "card_variant"
        constraints = [
            models.UniqueConstraint(fields=["card", "parallel"], name="card_variant_key"),
            models.CheckConstraint(condition=Q(print_run__gt=0), name="card_variant_print_run_check"),
        ]


class Grader(models.Model):
    """A grading company. Migration 0002 fills this table and the next."""

    id = models.SmallAutoField(primary_key=True)
    code = models.CharField()  # PSA, BGS, SGC, CGC, TAG
    name = models.CharField()
    cert_url = models.CharField(null=True, blank=True)  # one slab's page; null = the site has no direct link
    cert_page_url = models.CharField()  # the lookup page, where the number is typed in
    sort_order = models.SmallIntegerField(default=0)

    class Meta:
        db_table = "grader"
        constraints = [
            models.UniqueConstraint(fields=["code"], name="grader_code_key"),
            models.CheckConstraint(
                condition=Q(cert_url__startswith="https://", cert_url__contains="{cert}"),
                name="grader_cert_url_check",
            ),
        ]


class GraderGrade(models.Model):
    """Every grade a company gives. The list users pick from."""

    id = models.SmallAutoField(primary_key=True)
    grader = models.ForeignKey(Grader, models.PROTECT, db_index=False)
    code = models.CharField()  # 'psa-10', 'bgs-10-black'
    # Null = authentic, with no number.
    grade = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    label = models.CharField()  # '10', '10 Black Label', 'Authentic'
    sort_order = models.SmallIntegerField()  # best first

    class Meta:
        db_table = "grader_grade"
        constraints = [
            models.UniqueConstraint(fields=["code"], name="grader_grade_code_key"),
            models.UniqueConstraint(fields=["grader", "label"], name="grader_grade_label_key"),
            models.CheckConstraint(condition=Q(grade__range=(1, 10)), name="grader_grade_grade_check"),
        ]


class CardSearch(models.Model):
    """One flat row per card, rebuilt when its card changes."""

    card = models.OneToOneField(Card, models.CASCADE, primary_key=True)
    category_id = models.SmallIntegerField()
    release_id = models.BigIntegerField()
    year = models.SmallIntegerField()
    number = models.CharField()
    doc = models.TextField()  # norm(year brand release set title players teams number)
    tsv = models.GeneratedField(
        expression=SearchVector("doc", config="simple"), output_field=SearchVectorField(), db_persist=True
    )

    class Meta:
        db_table = "card_search"
        verbose_name_plural = "card search"
        indexes = [
            GinIndex(fields=["tsv"], name="card_search_tsv"),
            GinIndex(fields=["doc"], opclasses=["gin_trgm_ops"], name="card_search_trgm"),
            models.Index(fields=["release_id"], name="card_search_release"),
        ]
