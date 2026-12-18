from django.db import migrations


def setup(apps, schema_editor):
    from core.partitions import rotate

    rotate()


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [
        migrations.RunSQL(
            """CREATE TABLE samples (
 device_id bigint REFERENCES core_device(id) ON DELETE CASCADE,
 at timestamptz NOT NULL, value double precision NOT NULL, alarm boolean NOT NULL,
 PRIMARY KEY(device_id,at)) PARTITION BY RANGE(at)""",
            "DROP TABLE samples",
        ),
        migrations.RunPython(setup, migrations.RunPython.noop),
    ]
