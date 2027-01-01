import logging
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from allauth.account.adapter import get_adapter
from allauth.account.models import EmailAddress
from allauth.core.ratelimit import consume
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage, mailers
from django.db import transaction
from django.db.models import F, Func, JSONField, Value

from accounts.models import User
from accounts.queries import find_new_email, is_email_taken, people_to_email, sign_new_email
from shared.errors import Refused, Unavailable

logger = logging.getLogger(__name__)

# The key of a limit for the whole site.
EVERYONE = "everyone"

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


def may_add_account(request) -> bool:
    """Counts it too. Without an email to confirm the address, a new account would be of no use."""
    return consume(request, action="confirmations", key=EVERYONE, dry_run=True) and consume(
        request, action="new_account", key=EVERYONE
    )


def close_account(user: User) -> None:
    """Signs them out everywhere and keeps them out. Deletes nothing, so that evidence stays."""
    if user.is_staff:
        raise Refused("An admin’s account can’t be closed, because the site would have nobody to run it.")
    User.objects.filter(pk=user.pk).update(is_active=False)


def reopen_account(user: User) -> None:
    User.objects.filter(pk=user.pk).update(is_active=True)


def check_new_email(user: User, email: str, password: str) -> str:
    """The address as we would save it, or why it can't be asked for."""
    if not user.check_password(password):
        raise Refused("That isn’t your password.")
    email = _clean_email(email)
    if email == user.email:
        raise Refused("That is already your email address.")
    return email


def send_change_link(user: User, email: str) -> None:
    """Emails the link that changes their address to the new one. Until they open it, nothing changes.

    When someone else has that address, an email there says so. The page must not, or it would tell who has an account.
    """
    if is_email_taken(email, user):
        get_adapter().send_mail("account/email/email_in_use", email, {})
        return
    url = f"{settings.WEB_ORIGIN}/change-email/{quote(sign_new_email(user, email))}"
    get_adapter().send_mail("account/email/email_change", email, {"username": user.username, "change_url": url})


def change_email(user: User, key: str) -> None:
    """Uses the link, and tells the old address."""
    with transaction.atomic():
        # Locked, so that two links used at once can't both work.
        user = User.objects.select_for_update().get(pk=user.pk)
        old = user.email
        set_email(user, find_new_email(user, key))
    get_adapter().send_mail("account/email/email_changed", old, {"username": user.username})


def set_email(user: User, email: str) -> None:
    """Gives them this address, already confirmed. Emails nobody, so an admin can use it when emails don't arrive."""
    email = _clean_email(email)
    if is_email_taken(email, user):
        raise Refused("Another account has that address.")
    with transaction.atomic():
        EmailAddress.objects.filter(user=user).delete()
        EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
        user.email = email
        user.save(update_fields=["email"])


def _clean_email(email: str) -> str:
    try:
        return User._meta.get_field("email").clean(email.strip().lower(), None)
    except ValidationError:
        raise Refused("Enter a valid email address.") from None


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
