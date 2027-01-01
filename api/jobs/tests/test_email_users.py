import io
import smtplib

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.mail.backends.locmem import EmailBackend
from django.core.management import CommandError, call_command

SUBJECT, TEXT = "Our terms change", "They change on March 1.\nRead them on the site."


@pytest.fixture
def people(user, other_user):
    third = get_user_model().objects.create_user("third", "third@example.com", is_active=False)
    return [user, other_user, third]


@pytest.fixture
def email_users(people, monkeypatch, capsys):
    def run(*options, text=TEXT):
        monkeypatch.setattr("sys.stdin", io.StringIO(text))
        call_command("email_users", *options)
        return capsys.readouterr().out

    return run


def test_everyone_gets_an_email_of_their_own(email_users, people):
    assert "Sent to 3 people" in email_users(SUBJECT, "--yes")

    # A closed account too, and nobody sees another address.
    assert [each.recipients() for each in mail.outbox] == [[person.email] for person in people]
    assert {(each.subject, each.body) for each in mail.outbox} == {(SUBJECT, TEXT)}


def test_nothing_is_sent_without_yes(email_users):
    out = email_users(SUBJECT)

    assert TEXT in out and "3 people" in out and "Add --yes" in out
    assert not mail.outbox


def test_it_does_not_pretend_to_send_without_an_email_service(email_users, people, settings, capsys):
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}

    assert "No email service" in email_users(SUBJECT)
    with pytest.raises(CommandError, match="nothing was sent"):
        email_users(SUBJECT, "--yes")
    assert capsys.readouterr().out == ""  # no address in a log either
    assert email_users("--addresses").split() == [person.email for person in people]


def test_a_run_that_stops_can_go_on_without_sending_twice(email_users, people, monkeypatch):
    first, second, third = people
    send = EmailBackend.send_messages

    def fail_at_the_second(self, messages):
        if messages[0].to == [second.email]:
            raise smtplib.SMTPServerDisconnected("Too many today")
        return send(self, messages)

    with monkeypatch.context() as broken, pytest.raises(CommandError) as stopped:
        broken.setattr(EmailBackend, "send_messages", fail_at_the_second)
        email_users(SUBJECT, "--yes")

    assert "Sent to 1 of 3 people" in str(stopped.value) and "Too many today" in str(stopped.value)
    assert f"Go on with --after {first.pk}." in str(stopped.value)
    assert f"skip it with --after {second.pk}." in str(stopped.value)
    email_users(SUBJECT, "--yes", "--after", str(first.pk))
    assert [each.to for each in mail.outbox] == [[first.email], [second.email], [third.email]]


@pytest.mark.parametrize("options, text", [((), TEXT), ((SUBJECT,), " \n")])
def test_it_needs_a_subject_and_a_message(email_users, options, text):
    with pytest.raises(CommandError, match="needs a subject and a message"):
        email_users(*options, text=text)
