import json, secrets
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.db import connection, transaction
from core.models import Device
from core.partitions import month


class Command(BaseCommand):
    help = "Compare a bounded count to a full history count. Rolls back sample data."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        owner = User.objects.create(username=secrets.token_hex(16))
        device = Device.objects.create(
            owner=owner, name="Benchmark", digest=secrets.token_hex(32)
        )
        with connection.cursor() as c:
            for offset in (-2, -1, 0):
                c.execute(
                    """INSERT INTO samples (device_id,at,value,alarm)
    SELECT %s, %s::timestamptz + n * interval '1 minute', 5, false
    FROM generate_series(0,19999) n""",
                    [device.pk, month(offset)],
                )
            for label, condition, args in [
                ("Full history", "", []),
                ("One month", "AND at >= %s AND at < %s", [month(), month(1)]),
            ]:
                c.execute(
                    "EXPLAIN (ANALYZE,FORMAT JSON) SELECT count(*) FROM samples WHERE device_id=%s "
                    + condition,
                    [device.pk, *args],
                )
                plan = c.fetchone()[0][0]
                self.stdout.write(
                    f"{label}: {json.dumps(plan).count('Relation Name')} partitions scanned, {plan['Execution Time']} ms"
                )
        transaction.set_rollback(True)
