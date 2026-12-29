"""The public catalog. Nothing here reads the session, so Vercel can keep each answer."""

from typing import Literal

from django.http import HttpResponse
from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from catalog import queries
from catalog.models import SetKind
from catalog.rules import MARKS, ROOKIE, PrintRun
from shared.numbers import MAX_ID

router = Router()

PUBLIC = "public, max-age=0, s-maxage=3600"  # an hour at Vercel, and never in the browser


class SearchParams(Schema):
    q: str = Field("", max_length=200)
    player: int | None = Field(None, ge=1, le=MAX_ID)
    team: int | None = Field(None, ge=1, le=MAX_ID)
    release: int | None = Field(None, ge=1, le=MAX_ID)
    set: int | None = Field(None, ge=1, le=MAX_ID)
    kind: list[SetKind] = []
    mark: list[Literal[ROOKIE, *MARKS]] = []
    color: str | None = Field(None, max_length=50)
    print_run: list[PrintRun] = []
    page: int = Field(1, ge=1, le=100_000)


@router.get("/search", response=queries.SearchResults, operation_id="search_cards")
def search_cards(request, response: HttpResponse, params: Query[SearchParams]):
    response["Cache-Control"] = PUBLIC
    values = params.dict()
    kinds, marks, runs = (tuple(values.pop(name)) for name in ("kind", "mark", "print_run"))
    return queries.search_cards(queries.Filters(**values, kinds=kinds, marks=marks, print_runs=runs))


@router.get("/filters", response=queries.FilterOptions, operation_id="filter_options")
def filter_options(request, response: HttpResponse):
    response["Cache-Control"] = PUBLIC
    return queries.filter_options()


@router.get("/graders", response=list[queries.GraderOption], operation_id="list_graders")
def list_graders(request, response: HttpResponse):
    response["Cache-Control"] = PUBLIC
    return queries.list_graders()


@router.get("/cards/{int:card_id}", response=queries.CardSummary, operation_id="get_card")
def get_card(request, response: HttpResponse, card_id: int):
    card = queries.get_card(card_id) if card_id <= MAX_ID else None
    if card is None:
        raise HttpError(404, "There is no card with this number.")
    response["Cache-Control"] = PUBLIC
    return card
