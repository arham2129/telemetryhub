from django.core.management.base import BaseCommand

from core.tasks import maintain


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        maintain()
