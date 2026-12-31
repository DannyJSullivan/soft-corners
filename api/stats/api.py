"""The public player pages. Nothing here reads the session, so Vercel can keep each answer."""

from django.http import HttpResponse
from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from shared.caching import PUBLIC
from shared.numbers import MAX_ID
from stats import queries

router = Router()


class PlayerSearch(Schema):
    q: str = Field(max_length=60)
    page: int = Field(1, ge=1, le=100_000)


@router.get("", response=queries.FoundPlayers, operation_id="search_players")
def search_players(request, response: HttpResponse, params: Query[PlayerSearch]):
    response["Cache-Control"] = PUBLIC
    return queries.search_players(params.q, params.page)


@router.get("/{int:person_id}", response=queries.PlayerPage, operation_id="get_player")
def get_player(request, response: HttpResponse, person_id: int):
    player = queries.get_player(person_id) if person_id <= MAX_ID else None
    if player is None:
        raise HttpError(404, "There is no player with this number.")
    response["Cache-Control"] = PUBLIC
    return player
