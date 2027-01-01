from allauth.core.ratelimit import consume
from ninja import Router, Schema, Status
from ninja.security import django_auth

from accounts import services
from accounts.models import COUNT_GRADING_FEES, Theme
from shared.errors import Refused

router = Router(auth=django_auth)


class ThemeChoice(Schema):
    theme: Theme


@router.put("/theme", response={204: None}, operation_id="save_theme")
def save_theme(request, body: ThemeChoice):
    services.save_preference(request.user, "theme", body.theme)
    return Status(204, None)


class GradingFees(Schema):
    count: bool


@router.put("/grading-fees", response={204: None}, operation_id="save_grading_fees")
def save_grading_fees(request, body: GradingFees):
    services.save_preference(request.user, COUNT_GRADING_FEES, body.count)
    return Status(204, None)


@router.post("/confirm-email", response={204: None}, operation_id="send_confirmation")
def send_confirmation(request):
    # The same limit as for the email that allauth sends at sign-up.
    if not consume(request, action="confirm_email", key=request.user.email):
        raise Refused("We sent you one a moment ago. Look in your spam folder too, or try again in a few minutes.")
    services.send_confirmation(request.user)
    return Status(204, None)
