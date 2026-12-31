"""The public player pages. Nothing here reads the session, so Vercel can keep each answer."""

from django.http import HttpResponse
from ninja import Router
from ninja.errors import HttpError

from shared.caching import PUBLIC
from shared.numbers import MAX_ID
from stats import queries

router = Router()


@router.get("/{int:person_id}", response=queries.PlayerPage, operation_id="get_player")
def get_player(request, response: HttpResponse, person_id: int):
    player = queries.get_player(person_id) if person_id <= MAX_ID else None
    if player is None:
        raise HttpError(404, "There is no player with this number.")
    response["Cache-Control"] = PUBLIC
    return player
