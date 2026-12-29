"""What people own.

Two foreign keys on inventory_item also carry the user, so a card can't land in someone
else's inventory or purchase. They are plain SQL at the end of the first migration, and the
fields they cover say db_constraint=False. people/models.py explains db_index=False.
"""

from django.conf import settings
from django.contrib.postgres.functions import RandomUUID
from django.db import models
from django.db.models import Q

from catalog.models import CardVariant, GraderGrade


class Inventory(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, db_index=False)
    name = models.CharField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "inventory"
        verbose_name_plural = "inventories"
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="inventory_name_key"),
            models.UniqueConstraint(fields=["id", "user"], name="inventory_id_user_key"),
        ]


class Purchase(models.Model):
    """One time you paid: a single card, a lot or a box."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE)
    purchased_on = models.DateField(null=True, blank=True)
    source = models.CharField(null=True, blank=True)  # 'eBay', 'card show'
    # Everything paid, with tax and shipping.
    total_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    # What an exported file calls it. Unlike the primary key, it stays the same when the file is imported again.
    permanent_id = models.UUIDField(db_default=RandomUUID(), editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "purchase"
        constraints = [
            models.UniqueConstraint(fields=["user", "permanent_id"], name="purchase_permanent_id_key"),
            models.UniqueConstraint(fields=["id", "user"], name="purchase_id_user_key"),
            models.CheckConstraint(condition=Q(total_cost__gte=0), name="purchase_total_cost_check"),
        ]


class Condition(models.TextChoices):
    """How a raw card looks, best first, in the words of PSA's scale. rules.py says what each one means."""

    MINT = "mint"
    NEAR_MINT = "near_mint"
    EXCELLENT = "excellent"
    VERY_GOOD = "very_good"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"


class InventoryItem(models.Model):
    """One row per physical card. Everything is optional but the card."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, db_constraint=False)
    inventory = models.ForeignKey(Inventory, models.CASCADE, db_index=False, db_constraint=False)
    # Protected, so a catalog edit can never delete a user's card.
    variant = models.ForeignKey(CardVariant, models.PROTECT, null=True, blank=True)
    custom_name = models.CharField(null=True, blank=True)  # for a card the catalog does not have yet
    serial_number = models.IntegerField(null=True, blank=True)  # the 23 in 23/50
    sku = models.CharField(null=True, blank=True)
    condition = models.CharField(choices=Condition, null=True, blank=True)
    # Null = raw. The company comes from the grade.
    grade = models.ForeignKey(GraderGrade, models.PROTECT, null=True, blank=True, db_index=False)
    cert_number = models.CharField(null=True, blank=True)  # the number on the slab
    # Each user chooses whether this counts in cost.
    grading_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # The date and seller are on the purchase. The price is this card's share of it.
    purchase = models.ForeignKey(Purchase, models.SET_NULL, null=True, blank=True, db_constraint=False)
    purchase_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # True = the user typed that share, so it stays when the rest is split again. The database has the default
    # too, because the version before this one still adds cards while the migration runs.
    purchase_price_typed = models.BooleanField(default=False, db_default=False)
    sold_on = models.DateField(null=True, blank=True)
    sold_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # Fees and shipping.
    selling_costs = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # What the user thinks it is worth, and the day they said so.
    value_override = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    value_override_on = models.DateField(null=True, blank=True)
    storage_location = models.CharField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    permanent_id = models.UUIDField(db_default=RandomUUID(), editable=False)  # like the one of a purchase
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "inventory_item"
        constraints = [
            models.UniqueConstraint(fields=["user", "permanent_id"], name="inventory_item_permanent_id_key"),
            models.UniqueConstraint(
                fields=["user", "sku"], condition=Q(sku__isnull=False), name="one_sku_per_user"
            ),
            models.CheckConstraint(
                condition=Q(variant__isnull=False) | Q(custom_name__isnull=False),
                name="inventory_item_names_a_card",
            ),
            models.CheckConstraint(
                condition=Q(grade__isnull=False) | Q(cert_number__isnull=True),
                name="inventory_item_cert_needs_grade",
            ),
            models.CheckConstraint(
                condition=Q(grade__isnull=True) | Q(condition__isnull=True),
                name="inventory_item_graded_or_raw",
            ),
            models.CheckConstraint(
                condition=Q(condition__in=Condition.values), name="inventory_item_condition_check"
            ),
            models.CheckConstraint(condition=Q(serial_number__gt=0), name="inventory_item_serial_number_check"),
            models.CheckConstraint(condition=Q(grading_cost__gte=0), name="inventory_item_grading_cost_check"),
            models.CheckConstraint(condition=Q(purchase_price__gte=0), name="inventory_item_purchase_price_check"),
            models.CheckConstraint(
                condition=Q(purchase_price_typed=False) | Q(purchase_price__isnull=False),
                name="inventory_item_typed_share_has_price",
            ),
            models.CheckConstraint(
                condition=Q(sold_on__isnull=False) | Q(sold_price__isnull=True, selling_costs__isnull=True),
                name="inventory_item_sale_has_day",
            ),
            models.CheckConstraint(condition=Q(sold_price__gte=0), name="inventory_item_sold_price_check"),
            models.CheckConstraint(condition=Q(selling_costs__gte=0), name="inventory_item_selling_costs_check"),
            models.CheckConstraint(condition=Q(value_override__gte=0), name="inventory_item_value_override_check"),
            models.CheckConstraint(
                condition=Q(value_override__isnull=True, value_override_on__isnull=True)
                | Q(value_override__isnull=False, value_override_on__isnull=False),
                name="inventory_item_value_override_has_day",
            ),
        ]
        indexes = [
            models.Index(
                fields=["inventory"], condition=Q(sold_on__isnull=True), name="inventory_item_unsold"
            ),
        ]


class PhotoSide(models.TextChoices):
    FRONT = "front"
    BACK = "back"
    OTHER = "other"


class ItemPhoto(models.Model):
    """One photo of one physical card. rules/photos.py says which two files it has."""

    item = models.ForeignKey(InventoryItem, models.CASCADE)
    side = models.CharField(choices=PhotoSide)  # other = a close-up
    storage_key = models.CharField()
    size = models.IntegerField()  # of both files, in bytes
    created_at = models.DateTimeField(auto_now_add=True)
    sort_order = models.SmallIntegerField(default=0)

    class Meta:
        db_table = "item_photo"
        constraints = [
            models.CheckConstraint(condition=Q(side__in=PhotoSide.values), name="item_photo_side_check"),
            models.UniqueConstraint(fields=["storage_key"], name="item_photo_storage_key_key"),
            models.UniqueConstraint(
                fields=["item", "side"], condition=~Q(side=PhotoSide.OTHER), name="one_front_and_back_per_item"
            ),
        ]


class InventoryValue(models.Model):
    """Nightly snapshot, for the value-over-time chart."""

    inventory = models.ForeignKey(Inventory, models.CASCADE, db_index=False)
    as_of = models.DateField()
    market_value = models.DecimalField(max_digits=14, decimal_places=2)
    cost_basis = models.DecimalField(max_digits=14, decimal_places=2)
    priced_items = models.IntegerField()
    unpriced_items = models.IntegerField()  # shown beside the total, so gaps are visible

    class Meta:
        db_table = "inventory_value"
        constraints = [models.UniqueConstraint(fields=["inventory", "as_of"], name="inventory_value_key")]
