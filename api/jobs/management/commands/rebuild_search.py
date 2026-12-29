from django.core.management.base import BaseCommand

from catalog import queries, services


class Command(BaseCommand):
    help = "Writes every card's search text and every parallel's color again. Safe to repeat."

    def handle(self, **options):
        self.stdout.write(f"{services.rebuild_colors()} parallels changed color or finish")
        for release in queries.published_releases():
            self.stdout.write(f"{release.name}: {services.rebuild_search(release)} cards")
