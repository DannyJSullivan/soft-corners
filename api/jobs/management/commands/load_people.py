from django.core.management.base import BaseCommand

from integrations.chadwick import register
from people import services


class Command(BaseCommand):
    help = "Loads people from the Chadwick register. Safe to repeat. Run it before load_rosters."

    def handle(self, **options):
        report = services.load_register(register.people())
        self.stdout.write(f"{report.people_added} people added, {report.people_updated} updated")
