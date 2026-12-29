from django.db import migrations, models


class Migration(migrations.Migration):
    # No photo exists yet, so neither new column needs a real value for old rows.
    dependencies = [("inventory", "0003_purchases_and_sales")]

    operations = [
        migrations.AddField("itemphoto", "size", models.IntegerField(default=0), preserve_default=False),
        migrations.AddField("itemphoto", "created_at", models.DateTimeField(auto_now_add=True, default="2026-12-29T00:00Z"), preserve_default=False),
        migrations.AddConstraint(
            "itemphoto", models.UniqueConstraint(fields=["storage_key"], name="item_photo_storage_key_key")
        ),
        migrations.AddConstraint(
            "itemphoto",
            models.UniqueConstraint(
                condition=models.Q(("side", "other"), _negated=True),
                fields=["item", "side"],
                name="one_front_and_back_per_item",
            ),
        ),
    ]
