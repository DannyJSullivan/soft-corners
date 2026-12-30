"""Every call to NatStat's API v4 goes through here."""

import json
from collections.abc import Callable, Iterator
from http.client import HTTPException
from urllib.parse import quote
from urllib.request import urlopen

ADDRESS = "https://api4.natst.at"
# Endpoints whose rows come under another name.
ROWS = {"pitchfx": "pitchfx-detail"}


class NatStatError(Exception):
    pass


def _fetch(url: str) -> bytes:
    with urlopen(url, timeout=60) as response:
        return response.read()


class Client:
    """The key is part of every address, so no error may ever show an address."""

    def __init__(self, key: str, fetch: Callable[[str], bytes] = _fetch):
        if not key:
            raise NatStatError("NATSTAT_KEY is not set. Add it to .env.")
        self._key = key
        self._fetch = fetch

    def rows(self, endpoint: str, level: str, *values: str | int) -> Iterator[dict]:
        """Every row of an answer, however many pages it has."""
        # NatStat refuses commas sent as %2C, and "_" holds the place of values that aren't given.
        path = [endpoint, level, quote(",".join(map(str, values)), safe=",") or "_"]
        offset, more = 0, True
        while more:
            answer = self._get([*path, str(offset)] if offset else path)
            rows = answer[ROWS.get(endpoint, endpoint)]
            # An empty answer is a list, and any other is keyed by ID.
            yield from rows.values() if isinstance(rows, dict) else rows
            meta = answer["meta"]
            more = int(meta["page"]) < int(meta["pages-total"])
            offset += int(meta["results-max"])

    def _get(self, path: list[str]) -> dict:
        shown = "/".join(path)
        try:
            answer = json.loads(self._fetch(f"{ADDRESS}/{quote(self._key)}/{shown}"))
        except (OSError, HTTPException, ValueError) as error:
            # "from None" keeps the first error, which can hold the address, out of the log.
            raise NatStatError(self._hide(f"{shown}: {error}")) from None
        if answer.get("success") != "1":
            raise NatStatError(self._hide(f"{shown}: {answer.get('error')}"))
        return answer

    def _hide(self, text: str) -> str:
        return text.replace(quote(self._key), "[key]").replace(self._key, "[key]")
