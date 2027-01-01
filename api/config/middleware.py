import time

from django.conf import settings
from django.core.exceptions import MiddlewareNotUsed
from django.http import HttpResponseForbidden
from django.utils.crypto import constant_time_compare


def only_from_vercel(get_response):
    """Refuse a request without the secret header that Vercel adds.

    The API's own address is public, and only Vercel says truthfully who the visitor is.
    """
    if not settings.API_SECRET:
        raise MiddlewareNotUsed

    def middleware(request):
        if not constant_time_compare(request.headers.get("X-Api-Secret", ""), settings.API_SECRET):
            return HttpResponseForbidden(headers={"Cache-Control": "private, no-store"})
        return get_response(request)

    return middleware


def private_unless_public(get_response):
    """Tell caches to keep nothing, unless a public page sets its own Cache-Control.

    A response that read the session is always private, whatever the page asked for.
    """

    def middleware(request):
        response = get_response(request)
        if request.session.accessed or not response.has_header("Cache-Control"):
            response["Cache-Control"] = "private, no-store"
        return response

    return middleware


RESET_REQUEST = "/api/auth/browser/v1/auth/password/request"
SAME_WAIT = 0.5  # seconds, which is longer than either answer takes


def same_wait_for_every_address(get_response):
    """Answer everyone who asks for a new password after the same time.

    An address with an account takes more queries, so a faster answer would say that nobody has that address.
    """

    def middleware(request):
        if request.path != RESET_REQUEST:
            return get_response(request)
        start = time.monotonic()
        response = get_response(request)
        time.sleep(max(0, start + SAME_WAIT - time.monotonic()))
        return response

    return middleware
