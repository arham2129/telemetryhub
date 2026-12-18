import random
import time

from django.core.management.base import BaseCommand
from django.utils.timezone import now

from core.models import Device
from core.views import record


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        while True:
            for d in Device.objects.filter(
                owner__username="demo", name__startswith="Bay "
            ):
                record(d, [dict(at=now(), value=round(random.uniform(4, 9), 2))])
            time.sleep(5)
