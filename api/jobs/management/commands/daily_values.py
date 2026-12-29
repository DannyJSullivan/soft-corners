from django.core.management.base import BaseCommand
from django.utils import timezone

from inventory.services import save_daily_values


class Command(BaseCommand):
    help = "Saves what every inventory is worth today, for the chart. Running it twice on a day adds nothing."

    def handle(self, **options):
        day = timezone.now().date()
        self.stdout.write(f"Saved the value of {save_daily_values(day)} inventories for {day}")
