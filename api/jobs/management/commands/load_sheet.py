import sys

from django.core.management.base import BaseCommand, CommandError

from importing import queries, services


class Command(BaseCommand):
    help = "Saves a set sheet for review: load_sheet 'Where it came from' < sheet.txt. Adds nothing to the catalog."

    def add_arguments(self, parser):
        parser.add_argument("source_name", help="where the checklist came from, such as a site's name")

    def handle(self, source_name, **options):
        try:
            text = sys.stdin.buffer.read().decode("utf-8-sig")
            batch = services.save_sheet(text, source_name)
        except UnicodeDecodeError:
            raise CommandError("The sheet is not a UTF-8 text file.") from None
        except services.ImportRefused as error:
            raise CommandError(str(error)) from None

        saved = queries.batch_summary(batch.pk)
        self.stdout.write(
            f"Import {batch.pk}: {len(saved.sets)} sets, {saved.cards} cards and {saved.combinations} card and "
            f"parallel combinations, from {saved.lines} lines with {saved.names} different names"
        )
        self.stdout.write(f"{len(saved.problems)} things to check")
        for problem in saved.problems:
            self.stdout.write(f"  - {problem}")
