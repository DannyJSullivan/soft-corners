from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from integrations.natstat.client import Client, NatStatError
from jobs import update_stats
from shared.errors import Refused, Unavailable


class Command(BaseCommand):
    help = (
        "Counts stats again from the saved files, without Interstat. Without days, it only takes the files "
        "that had lines it couldn't save."
    )

    def add_arguments(self, parser):
        parser.add_argument("since", nargs="?", type=date.fromisoformat, metavar="YYYY-MM-DD")
        parser.add_argument("until", nargs="?", type=date.fromisoformat, metavar="YYYY-MM-DD")

    def handle(self, since, until, **options):
        days = None
        if since:
            days = {since + timedelta(days=n) for n in range(((until or since) - since).days + 1)}
        try:
            for line in update_stats.rebuild(days, Client(settings.NATSTAT_KEY), update_stats.raw_store()):
                self.stdout.write(line)
        except (NatStatError, Refused, Unavailable) as error:
            raise CommandError(str(error)) from None
        self.stdout.write("Done")
