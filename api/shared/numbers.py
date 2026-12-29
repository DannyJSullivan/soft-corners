"""The largest numbers that the database's columns hold."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field

MAX_INTEGER = 2**31 - 1
MAX_ID = 2**63 - 1
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
