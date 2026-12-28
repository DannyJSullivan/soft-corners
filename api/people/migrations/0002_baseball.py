from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("people", "0001_initial")]

    operations = [
        migrations.RunSQL(
            "INSERT INTO category (code, name, kind) VALUES ('baseball', 'Baseball', 'sport')",
            "DELETE FROM category WHERE code = 'baseball'",
        ),
    ]
