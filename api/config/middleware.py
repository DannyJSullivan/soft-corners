import time
from threading import BoundedSemaphore

from django.conf import settings
from django.core.exceptions import MiddlewareNotUsed
from django.http import HttpResponse, HttpResponseForbidden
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
SIGN_IN = "/api/auth/browser/v1/auth/login"
# How many of these can run at the same time. Each keeps a thread for up to a few seconds, and api/Dockerfile gives the
# whole site 8, so some are always left for everything else, however many visitors try.
AT_ONCE = {SIGN_UP: 2, SIGN_IN: 2, RESET_REQUEST: 1}
# In seconds, and longer than any answer takes. Signing up hashes a password, which is slow on purpose, and slowest on the Pi.
SAME_WAIT = {RESET_REQUEST: 0.5, SIGN_UP: 3}


def few_at_once(get_response):
    """Refuse what is over AT_ONCE right away, because waiting for a place would take a thread too."""
    places = {path: BoundedSemaphore(number) for path, number in AT_ONCE.items()}

    def middleware(request):
        place = places.get(request.path)
        if place is None:
            return get_response(request)
        if not place.acquire(blocking=False):
            return HttpResponse(status=429, headers={"Retry-After": "5"})
        try:
            return get_response(request)
        finally:
            place.release()

    return middleware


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
