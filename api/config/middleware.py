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
SIGN_UP = "/api/auth/browser/v1/auth/signup"
# In seconds, and longer than any answer takes. Signing up hashes a password, which is slow on purpose, and slowest on the Pi.
SAME_WAIT = {RESET_REQUEST: 0.5, SIGN_UP: 3}


def same_wait_for_every_address(get_response):
    """Answer everyone who signs up or asks for a new password after the same time.

    The work differs when an address has an account, so the time of the answer would say whether it has one.
    """

    def middleware(request):
        start = time.monotonic()
        response = get_response(request)
        # Only these two are about an address. A mistake or a refusal comes at once, because whoever waits here
        # takes one of the few threads that the whole site has.
        if request.path in SAME_WAIT and response.status_code in (200, 401):
            time.sleep(max(0, start + SAME_WAIT[request.path] - time.monotonic()))
        return response

    return middleware
