from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from integrations.natstat.client import Client, NatStatError
from jobs import update_stats
from shared.errors import Refused, Unavailable


class Command(BaseCommand):
    help = (
        "Saves the pitches of days whose games are saved already, and counts their swings. It doesn't use "
        "Interstat. Safe to repeat."
    )

    def add_arguments(self, parser):
        parser.add_argument("since", type=date.fromisoformat, metavar="YYYY-MM-DD")
        parser.add_argument("until", nargs="?", type=date.fromisoformat, metavar="YYYY-MM-DD")

    def handle(self, since, until, **options):
        days = {since + timedelta(days=n) for n in range(((until or since) - since).days + 1)}
        if not days:
            raise CommandError("The first day has to come before the last.")
        try:
            for line in update_stats.load_pitches(days, Client(settings.NATSTAT_KEY), update_stats.raw_store()):
                self.stdout.write(line)
        except (NatStatError, Refused, Unavailable) as error:
            raise CommandError(str(error)) from None
        self.stdout.write("Done")
