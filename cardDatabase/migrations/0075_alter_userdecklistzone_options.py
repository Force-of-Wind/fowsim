from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("cardDatabase", "0074_backfill_grouping_key"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="userdecklistzone",
            options={"ordering": ["position", "pk"]},
        ),
    ]
