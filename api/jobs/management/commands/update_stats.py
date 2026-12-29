from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from integrations.natstat.client import Client, NatStatError
from integrations.natstat.interstat import Interstat
from jobs import update_stats
from shared.errors import Refused, Unavailable

# NatStat's days are Eastern ones, and so is a game that ends after midnight.
EASTERN = ZoneInfo("America/New_York")


class Command(BaseCommand):
    help = "Saves the finished games of today and yesterday, or of other days. Safe to repeat."

    def add_arguments(self, parser):
        parser.add_argument("--since", type=date.fromisoformat, metavar="YYYY-MM-DD")
        parser.add_argument("--until", type=date.fromisoformat, metavar="YYYY-MM-DD", help="Today, if left out.")

    def handle(self, since, until, **options):
        today = datetime.now(EASTERN).date()
        until = until or today
        since = since or until - timedelta(days=1)
        if not since <= until <= today:
            raise CommandError("The first day has to come before the last, and neither can be in the future.")
        days = [since + timedelta(days=n) for n in range((until - since).days + 1)]
        try:
            interstat = Interstat(settings.NATSTAT_INTERSTAT_SECRET)
            for line in update_stats.update(days, interstat, Client(settings.NATSTAT_KEY), update_stats.raw_store()):
                self.stdout.write(line)
        except (NatStatError, Refused, Unavailable) as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"Stats are up to date for {since} to {until}")
