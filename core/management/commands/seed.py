import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    def handle(self, *args, **options):
        user, created = User.objects.get_or_create(username="demo")
        if created:
            user.set_password(os.environ.get("DEMO_PASSWORD", "demo-local"))
            user.save()
        import math
        import random
        import secrets
        from datetime import timedelta

        from django.utils.timezone import now

        from core.models import Device, Reading
        from core.views import digest

        rng = random.Random(41)
        for k, name in enumerate(
            [
                "Bay 01 · Dairy",
                "Bay 02 · Produce",
                "Bay 03 · Dispatch",
                "Bay 04 · Returns",
            ]
        ):
            d, _ = Device.objects.get_or_create(
                owner=user,
                name=name,
                defaults={"digest": digest(secrets.token_hex(24))},
            )
            if not d.readings.exists():
                end = now()
                for j in range(193):
                    v = round(
                        5
                        + k * 0.25
                        + math.sin(j / 5) * 1.3
                        + rng.uniform(-0.45, 0.45)
                        + 4 * math.exp(-(((j - 168) / 5) ** 2)),
                        2,
                    )
                    Reading.objects.create(
                        device=d,
                        at=end - timedelta(minutes=(192 - j) * 15),
                        value=v,
                        alarm=v > d.limit,
                    )
