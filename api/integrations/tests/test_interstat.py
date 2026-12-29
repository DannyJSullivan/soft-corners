import json
from urllib.error import HTTPError, URLError

import pytest

from integrations.natstat import interstat
from integrations.natstat.client import NatStatError
from integrations.natstat.interstat import Interstat

SECRET, TOKEN = "account-secret", "ist_token"
CONNECTED = {"success": "1", "session": {"token": TOKEN}}


class Service:
    """Gives the answers in order, and remembers every call."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, url, headers):
        self.calls.append((url.removeprefix("https://v2.interst.at/"), headers))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, bytes) else json.dumps(answer).encode()


@pytest.fixture(autouse=True)
def pauses(monkeypatch):
    taken = []
    monkeypatch.setattr(interstat.time, "sleep", taken.append)
    return taken


def refusal(message):
    return {"success": "0", "error": {"message": message, "detail": "calls from 203.0.113.5"}}


def test_it_connects_once_and_sends_keys_only_in_headers():
    service = Service(CONNECTED, {"success": "1", "a": 1}, {"success": "1", "b": 2})
    client = Interstat(SECRET, service)
    assert service.calls == []  # not before the first question

    assert client.get("game/mlb/1")["a"] == 1
    assert client.get("game/mlb/2")["b"] == 2

    assert service.calls == [
        ("session?mode=token", {"X-Interstat-Secret": SECRET}),
        ("game/mlb/1", {"Authorization": f"Bearer {TOKEN}"}),
        ("game/mlb/2", {"Authorization": f"Bearer {TOKEN}"}),
    ]


def test_no_data_is_not_an_error():
    assert Interstat(SECRET, Service(CONNECTED, refusal("NO_DATA"))).get("game/mlb/2026-12-25") is None


@pytest.mark.parametrize("message", ["CONNECTION_REPLACED", "OTHER_CONNECTION_ACTIVE", "CONNECTION_PAUSED"])
def test_a_lost_connection_is_never_taken_back(message):
    service = Service(CONNECTED, refusal(message))

    with pytest.raises(NatStatError, match=message) as raised:
        Interstat(SECRET, service).get("game/mlb/1")

    assert len(service.calls) == 2
    assert "203.0.113.5" not in str(raised.value)


@pytest.mark.parametrize("answer", [URLError("no route"), refusal("SUBSCRIPTION_EXPIRED"), b"<html>"])
def test_connecting_is_tried_once(answer):
    service = Service(answer)

    with pytest.raises(NatStatError) as raised:
        Interstat(SECRET, service).get("game/mlb/1")

    assert len(service.calls) == 1
    assert SECRET not in str(raised.value)


def test_a_busy_service_gets_two_more_tries(pauses):
    busy = HTTPError("https://v2.interst.at/x", 503, "Service Unavailable", {}, None)
    assert Interstat(SECRET, Service(CONNECTED, busy, busy, {"success": "1"})).get("x") == {"success": "1"}
    assert pauses == [5, 20]

    service = Service(CONNECTED, busy, busy, busy)
    with pytest.raises(NatStatError, match="x: HTTP Error 503"):
        Interstat(SECRET, service).get("x")
    assert len(service.calls) == 4


def test_a_refused_call_is_not_repeated(pauses):
    refused = HTTPError("https://v2.interst.at/x", 403, "Forbidden", {}, None)
    with pytest.raises(NatStatError, match="403"):
        Interstat(SECRET, Service(CONNECTED, refused)).get("x")
    assert pauses == []


def test_a_missing_secret_is_explained():
    with pytest.raises(NatStatError, match="NATSTAT_INTERSTAT_SECRET is not set"):
        Interstat("")
