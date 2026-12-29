from django.conf import settings
from django.db import models
from django.db.models import Q

from catalog.models import CardVariant, GraderGrade


MANUAL = "manual"  # the source of every price that a user typed in. A migration adds it.


class PriceSource(models.Model):
    id = models.SmallAutoField(primary_key=True)
    code = models.CharField()  # 'manual', 'sportscardspro' ...
    public_display = models.BooleanField(default=False)  # does its license let other users see it?
    must_purge = models.BooleanField(default=False)  # must we delete it if we stop paying?

    class Meta:
        db_table = "price_source"
        constraints = [models.UniqueConstraint(fields=["code"], name="price_source_code_key")]


class VariantExternalId(models.Model):
    """A price source's own ID for a variant."""

    source = models.ForeignKey(PriceSource, models.PROTECT, db_index=False)
    external_id = models.CharField()
    variant = models.ForeignKey(CardVariant, models.CASCADE, db_index=False)

    class Meta:
        db_table = "variant_external_id"
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="variant_external_id_key"),
            models.UniqueConstraint(fields=["variant", "source"], name="variant_external_id_one_per_source"),
        ]


class PricePoint(models.Model):
    """Append-only: one shared price per card, grade, source and day, and any number of sales that users saved."""

    variant = models.ForeignKey(CardVariant, models.PROTECT, db_index=False)
    grade = models.ForeignKey(GraderGrade, models.PROTECT, null=True, blank=True, db_index=False)  # null = raw
    source = models.ForeignKey(PriceSource, models.PROTECT, db_index=False)
    as_of = models.DateField()
    price = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")
    sample_size = models.IntegerField(null=True, blank=True)  # number of sales behind it, when the source says
    source_url = models.CharField(null=True, blank=True)  # the sale a user looked up and typed in
    # Set = private to that user.
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, null=True, blank=True)

    class Meta:
        db_table = "price_point"
        constraints = [
            models.UniqueConstraint(
                fields=["variant", "grade", "source", "as_of"],
                condition=Q(owner__isnull=True),
                nulls_distinct=False,
                name="price_point_key",
            ),
            models.CheckConstraint(condition=Q(price__gte=0), name="price_point_price_check"),
        ]
        # Finds the newest sale that a user saved for a card.
        indexes = [models.Index(fields=["variant", "owner", "-as_of"], name="price_point_newest")]
