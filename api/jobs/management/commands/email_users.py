import sys

from django.core.management.base import BaseCommand, CommandError

from accounts.queries import people_to_email
from accounts.services import can_send_email, email_everyone
from shared.errors import Unavailable


class Command(BaseCommand):
    help = "Emails everyone with an account, such as before the terms change. The message comes from a file: < FILE"

    def add_arguments(self, parser):
        parser.add_argument("subject", nargs="?")
        parser.add_argument("--yes", action="store_true", help="send it")
        parser.add_argument("--after", type=int, default=0, metavar="NUMBER", help="go on after this account")
        parser.add_argument("--addresses", action="store_true", help="only list the addresses")

    def handle(self, subject, yes, after, addresses, **options):
        if addresses:
            for _, email in people_to_email(after):
                self.stdout.write(email)
            return
        text = sys.stdin.read().strip() if subject else ""
        if not text:
            raise CommandError('It needs a subject and a message: email_users "SUBJECT" < FILE')
        if yes:
            try:
                self.stdout.write(f"Sent to {email_everyone(subject, text, after)} people")
            except Unavailable as error:
                raise CommandError(str(error)) from None
            return
        count = len(people_to_email(after))
        self.stdout.write(f"Subject: {subject}\n\n{text}\n\nThis would go to {count} people, one email each.")
        if can_send_email():
            self.stdout.write("Add --yes to send it.")
        else:
            self.stdout.write("No email service is set up here. --addresses lists who to send it to yourself, in BCC.")
