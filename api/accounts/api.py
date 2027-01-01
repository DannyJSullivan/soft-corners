from allauth.core.ratelimit import consume
from allauth.headless.account.views import SignupView
from allauth.headless.base.response import RateLimitResponse
from ninja import Field, Router, Schema, Status
from ninja.security import django_auth

from accounts import queries, services
from accounts.models import COUNT_GRADING_FEES, Theme
from shared.errors import Refused

router = Router(auth=django_auth)


class SignUp(SignupView):
    def post(self, request, *args, **kwargs):
        """Only called when the form has no mistakes, so those don't count as accounts."""
        if not services.may_add_account(request):
            answer = RateLimitResponse(request)
            answer["Retry-After"] = "86400"
            return answer
        return super().post(request, *args, **kwargs)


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


class NewEmail(Schema):
    email: str = Field(max_length=1000)
    password: str = Field(max_length=1000)


@router.post("/new-email", response={204: None}, operation_id="send_change_link")
def send_change_link(request, body: NewEmail):
    # The same limit as where allauth asks for a password again.
    if not consume(request, action="reauthenticate", user=request.user):
        raise Refused("Too many tries. Wait a minute.")
    email = services.check_new_email(request.user, body.email, body.password)
    # The same limits as for the email that allauth sends at sign-up.
    if not consume(request, action="confirm_email", key=email):
        raise Refused("We already sent an email there. Look in your spam folder too, or try again later.")
    if not consume(request, action="new_email", user=request.user):
        raise Refused("You can ask for 5 links a day. Try again tomorrow.")
    services.send_change_link(request.user, email)
    return Status(204, None)


class ChangeLink(Schema):
    key: str = Field(max_length=2000)


class FoundEmail(Schema):
    email: str


@router.post("/change-email/check", response=FoundEmail, operation_id="check_change_link")
def check_change_link(request, body: ChangeLink):
    return {"email": queries.find_new_email(request.user, body.key)}


@router.post("/change-email", response={204: None}, operation_id="change_email")
def change_email(request, body: ChangeLink):
    services.change_email(request.user, body.key)
    return Status(204, None)
