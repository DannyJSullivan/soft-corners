import logging
from concurrent.futures import ThreadPoolExecutor

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.mail import EmailMessage, mailers
from django.db.models import F, Func, JSONField, Value

from accounts.models import User
from accounts.queries import people_to_email
from shared.errors import Refused, Unavailable

logger = logging.getLogger(__name__)

# One email at a time, in a thread of its own. Python waits for the last one before it stops.
_sender = ThreadPoolExecutor(max_workers=1, thread_name_prefix="emails")


def save_preference(user: User, name: str, value: object) -> None:
    """Changes one preference and leaves the others, in one step, so that two changes at once both stay."""
    joined = Func(
        F("preferences"),
        Value({name: value}, JSONField()),
        template="(%(expressions)s)",
        arg_joiner=" || ",
        output_field=JSONField(),
    )
    User.objects.filter(pk=user.pk).update(preferences=joined)
    user.preferences = {**user.preferences, name: value}


def close_account(user: User) -> None:
    """Signs them out everywhere and keeps them out. Deletes nothing, so that evidence stays."""
    if user.is_staff:
        raise Refused("An admin’s account can’t be closed, because the site would have nobody to run it.")
    User.objects.filter(pk=user.pk).update(is_active=False)


def reopen_account(user: User) -> None:
    User.objects.filter(pk=user.pk).update(is_active=True)


def send_confirmation(user: User) -> None:
    """Emails the link that confirms their address."""
    # An account made with createsuperuser has no row for its address yet.
    address, _ = EmailAddress.objects.get_or_create(user=user, email=user.email, defaults={"primary": True})
    if address.verified:
        raise Refused("Your email address is already confirmed.")
    address.send_confirmation()


def send_later(message: EmailMessage) -> None:
    """Sends it in the background, so that nobody waits for the email service, and a problem there never stops
    someone from signing up."""
    _sender.submit(_send, message)


def _send(message: EmailMessage) -> None:
    try:
        message.send()
    except Exception as error:
        # Only what kind of problem it is. Its text can have the address in it, and our logs have none.
        logger.error("An email was not sent: %s %s", type(error).__name__, getattr(error, "smtp_code", ""))


def can_send_email() -> bool:
    """Not while emails are only printed to the log."""
    return settings.MAILERS["default"]["BACKEND"] != "django.core.mail.backends.console.EmailBackend"


def email_everyone(subject: str, text: str, after: int = 0) -> int:
    """One email for each person, so that nobody sees another address. Returns how many were sent.

    It stops at the first problem, and says after which account to go on, so that nobody gets it twice.
    """
    if not can_send_email():
        raise Unavailable("No email service is set up here, so nothing was sent.")
    people = people_to_email(after)
    sent = 0
    try:
        with mailers["default"] as mailer:  # one connection for all of them
            for number, email in people:
                mailer.send_messages([EmailMessage(subject, text, to=[email])])
                sent, after = sent + 1, number
    except OSError as error:  # every error of SMTP and of a connection is one
        problem = f"Sent to {sent} of {len(people)} people, then it stopped: {error}\nGo on with --after {after}."
        if sent < len(people):
            problem += f" If the problem is the next address, skip it with --after {people[sent][0]}."
        raise Unavailable(problem) from error
    return sent
