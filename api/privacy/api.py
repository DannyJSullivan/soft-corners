from allauth.core.ratelimit import consume
from django.contrib.auth import logout
from ninja import Field, Router, Schema, Status
from ninja.security import django_auth

from privacy import services
from shared.errors import Refused

router = Router(auth=django_auth)


class Password(Schema):
    password: str = Field(max_length=1000)


@router.post("/delete-account", response={204: None}, operation_id="delete_account")
def delete_account(request, body: Password):
    # The same limit as where allauth asks for a password again.
    if not consume(request, action="reauthenticate", user=request.user):
        raise Refused("Too many tries. Wait a minute.")
    services.delete_account(request.user, body.password)
    logout(request)
    return Status(204, None)
