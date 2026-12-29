import django.contrib.postgres.functions
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    # The database makes up the IDs: one for each row it has, and for the rows that the version before this one
    # still adds while the migration runs.
    dependencies = [
        ("inventory", "0004_photos"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            "inventoryitem",
            "permanent_id",
            models.UUIDField(db_default=django.contrib.postgres.functions.RandomUUID(), editable=False),
        ),
        migrations.AddField(
            "purchase",
            "permanent_id",
            models.UUIDField(db_default=django.contrib.postgres.functions.RandomUUID(), editable=False),
        ),
        migrations.AddConstraint(
            "inventoryitem",
            models.UniqueConstraint(fields=["user", "permanent_id"], name="inventory_item_permanent_id_key"),
        ),
        migrations.AddConstraint(
            "purchase", models.UniqueConstraint(fields=["user", "permanent_id"], name="purchase_permanent_id_key")
        ),
    ]
