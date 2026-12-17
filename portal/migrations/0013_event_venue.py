from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0012_backfill_reunion_qr_and_batches"),
    ]

    operations = [
        migrations.AddField(
            model_name="event",
            name="venue",
            field=models.CharField(blank=True, max_length=200),
        ),
    ]
