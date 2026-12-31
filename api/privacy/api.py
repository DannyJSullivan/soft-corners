from typing import Annotated

from allauth.core.ratelimit import consume
from django.contrib.auth import logout
from ninja import Field, Query, Router, Schema, Status
from ninja.security import django_auth

from privacy import queries, services
from privacy.rules import MOST_LINKS
from shared.errors import Refused
from shared.numbers import MAX_ID

router = Router(auth=django_auth)

Id = Annotated[int, Field(ge=1, le=MAX_ID)]


class Password(Schema):
    password: str = Field(max_length=1000)


@router.get("/download", response=queries.Download, operation_id="get_download")
def get_download(request):
    return queries.get_download(request.user)


@router.get("/download/photos", response=list[queries.PhotoLink], operation_id="photo_links")
def photo_links(request, photo: Annotated[list[Id], Query(min_length=1, max_length=MOST_LINKS)]):
    return queries.photo_links(request.user, photo)


@router.post("/delete-account", response={204: None}, operation_id="delete_account")
def delete_account(request, body: Password):
    # The same limit as where allauth asks for a password again.
    if not consume(request, action="reauthenticate", user=request.user):
        raise Refused("Too many tries. Wait a minute.")
    services.delete_account(request.user, body.password)
    logout(request)
    return Status(204, None)
