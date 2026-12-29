"""The sales that a user saved. Every call needs a signed-in user, and answers only about that user's rows."""

from datetime import date
from typing import Annotated

from ninja import Query, Router, Schema, Status
from ninja.security import django_auth
from pydantic import AfterValidator, Field

from pricing import queries, services
from pricing.rules import site_name
from shared.numbers import MAX_ID, Money

router = Router(auth=django_auth)

Id = Annotated[int, Field(ge=1, le=MAX_ID)]


def _web_page(url: str) -> str | None:
    url = url.strip()
    if url and not site_name(url):
        raise ValueError("This is not a link to a web page.")
    return url or None


class NewSale(Schema):
    version_id: Id
    grade_id: Id | None = None
    price: Money
    sold_on: date
    url: Annotated[str, Field(max_length=2000), AfterValidator(_web_page)] | None = None


@router.get("", response=list[queries.SavedSale], operation_id="saved_sales")
def saved_sales(request, card: Annotated[Id, Query()]):
    return queries.saved_sales(request.user, card)


@router.post("", response={204: None}, operation_id="save_sale")
def save_sale(request, body: NewSale):
    services.save_sale(request.user, **body.dict())
    return Status(204, None)


@router.delete("/{int:sale_id}", response={204: None}, operation_id="remove_sale")
def remove_sale(request, sale_id: int):
    services.remove_sale(request.user, sale_id)
    return Status(204, None)
