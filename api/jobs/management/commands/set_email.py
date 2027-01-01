from django.core.management.base import BaseCommand, CommandError

from accounts.queries import find_user
from accounts.services import set_email
from shared.errors import NotFound, Refused


class Command(BaseCommand):
    help = "Gives someone this email address, already confirmed, so that they can sign in. Emails nobody."

    def add_arguments(self, parser):
        parser.add_argument("name", help="their username or email")
        parser.add_argument("email", help="the address, which can be the one they have")

    def handle(self, name, email, **options):
        try:
            user = find_user(name)
            set_email(user, email)
        except (NotFound, Refused) as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"{user.username}, number {user.pk}, now has {user.email}, and it is confirmed")
