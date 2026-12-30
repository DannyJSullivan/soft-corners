from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('stats', '0002_playoff_games'),
    ]

    operations = [
        migrations.AddField(
            model_name='statline',
            name='swings',
            field=models.JSONField(blank=True, null=True),
        ),
    ]
