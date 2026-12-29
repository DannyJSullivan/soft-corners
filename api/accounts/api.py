from ninja import Router, Schema, Status
from ninja.security import django_auth

from accounts import services
from accounts.models import COUNT_GRADING_FEES, Theme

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
