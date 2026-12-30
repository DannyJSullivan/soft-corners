from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management.base import BaseCommand, CommandError

from integrations.retrosheet import seasons, teams
from people.ports import RETROSHEET_ID
from people.services import load_clubs
from shared.errors import Refused
from stats.services import save_seasons


class Command(BaseCommand):
    help = "Loads MLB season totals since 1895 from Retrosheet. Safe to repeat. Run it after load_people."

    def add_arguments(self, parser):
        parser.add_argument(
            "folder",
            nargs="?",
            type=Path,
            help="Has batting.zip, pitching.zip and allplayers.zip. Without it, they are downloaded.",
        )

    def handle(self, folder, **options):
        try:
            if folder:
                self._load(folder)
                return
            with TemporaryDirectory() as temporary:
                self.stdout.write("Downloading about 95 MB")
                seasons.download(Path(temporary))
                self._load(Path(temporary))
        except (teams.RetrosheetError, Refused, OSError) as error:
            raise CommandError(str(error)) from None

    def _load(self, folder):
        team_ids = load_clubs("baseball", list(teams.clubs()))
        lines, unknown = 0, set()
        for season, season_lines in seasons.seasons(folder):
            report = save_seasons("retrosheet", RETROSHEET_ID, season, season_lines, team_ids)
            lines += len(season_lines) - len(report.unknown)
            unknown |= {(line.player_id, season, line.team_name) for line in report.unknown}
            if report.added or report.changed or report.removed:
                self.stdout.write(
                    f"{season}: {report.added} added, {report.changed} changed, {report.removed} removed"
                )
        self.stdout.write(f"{lines} season totals are up to date")
        if unknown:
            self._show(unknown, seasons.names(folder))

    def _show(self, unknown, names):
        played = {}
        for player_id, season, team in sorted(unknown):
            played.setdefault(player_id, []).append(f"{season} {team}")
        self.stdout.write(
            f"Not saved: {len(unknown)} seasons of {len(played)} people that load_people doesn't have"
        )
        for player_id, where in played.items():
            self.stdout.write(f"  {names.get(player_id, 'Unknown')} ({player_id}): {', '.join(where)}")
