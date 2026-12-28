from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from integrations.natstat import rosters
from integrations.natstat.client import Client, NatStatError
from people import services


class Command(BaseCommand):
    help = "Loads NatStat's rosters, one call per team. Each season is saved on its own. Safe to repeat."

    def add_arguments(self, parser):
        parser.add_argument("level", choices=rosters.LEVELS)
        parser.add_argument("seasons", nargs="+", type=int, metavar="season")

    def handle(self, level, seasons, **options):
        try:
            client = Client(settings.NATSTAT_KEY)
            for season in seasons:
                # Fetch everything first, so the database isn't kept waiting on NatStat.
                season_rosters = list(rosters.rosters(client, level, season))
                report = services.load_rosters("baseball", rosters.source(level), season_rosters)
                self._show(level, season, report)
        except NatStatError as error:
            raise CommandError(str(error)) from None

    def _show(self, level, season, report):
        self.stdout.write(
            f"{level} {season}: {report.roster_rows_added} roster rows, {report.teams_added} teams and "
            f"{report.people_added} people added"
        )
        for problem, players in (
            ("No MLB ID, so not saved", report.without_mlb_id),
            ("NatStat ID disagrees with the saved one", report.id_conflicts),
        ):
            if players:
                self.stdout.write(f"  {problem}: {', '.join(players)}")
