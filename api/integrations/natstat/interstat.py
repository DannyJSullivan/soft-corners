"""Every call to NatStat's Interstat v2 goes through here.

The account allows one connection at a time, and pauses for an hour after six changes in an hour. So
a run connects once, at its first call, and never again. When something else takes the connection,
the run stops: taking it back could go on until the account is paused.
"""

import json
import time
from collections.abc import Callable, Mapping
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from integrations.natstat.client import NatStatError

ADDRESS = "https://v2.interst.at"
# In seconds, before each new try of a call that got no answer.
PAUSES = (5, 20)


def _fetch(url: str, headers: Mapping[str, str]) -> bytes:
    with urlopen(Request(url, headers=dict(headers)), timeout=60) as response:
        return response.read()


class Interstat:
    """The secret and the token only travel in headers, so an address is safe to show."""

    def __init__(self, secret: str, fetch: Callable[[str, Mapping[str, str]], bytes] = _fetch):
        if not secret:
            raise NatStatError("NATSTAT_INTERSTAT_SECRET is not set.")
        self._secret = secret
        self._fetch = fetch
        self._token = ""

    def get(self, path: str) -> dict | None:
        """None = NatStat has nothing for this."""
        if not self._token:
            self._token = self._connect()
        for pause in (*PAUSES, None):
            try:
                answer = self._ask(path, {"Authorization": f"Bearer {self._token}"})
                break
            except (OSError, HTTPException) as error:
                # A 4xx answer would be the same the next time.
                if pause is None or (isinstance(error, HTTPError) and error.code < 500):
                    raise NatStatError(f"{path}: {error}") from None
                time.sleep(pause)
        if answer.get("success") == "1":
            return answer
        problem = answer.get("error") or {}
        if problem.get("message") == "NO_DATA":
            return None
        raise NatStatError(f"{path}: {problem.get('message')}")

    def _connect(self) -> str:
        """Never tried twice, because each try can count as a change of connection."""
        try:
            answer = self._ask("session?mode=token", {"X-Interstat-Secret": self._secret})
        except (OSError, HTTPException) as error:
            raise NatStatError(f"Interstat did not connect: {error}") from None
        if answer.get("success") != "1":
            raise NatStatError(f"Interstat did not connect: {(answer.get('error') or {}).get('message')}")
        return answer["session"]["token"]

    def _ask(self, path: str, headers: Mapping[str, str]) -> dict:
        body = self._fetch(f"{ADDRESS}/{path}", headers)
        try:
            return json.loads(body)
        except ValueError:
            raise NatStatError(f"{path.partition('?')[0]}: the answer is not JSON") from None
