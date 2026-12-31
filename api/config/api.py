"""The one NinjaAPI. Each feature's router is added here."""

import logging

from ninja import NinjaAPI, Schema

from accounts.api import router as accounts_router
from catalog.api import router as catalog_router
from inventory.api import router as inventory_router
from pricing.api import router as pricing_router
from privacy.api import router as privacy_router
from shared.errors import NotFound, Refused, Unavailable
from stats.api import router as stats_router

logger = logging.getLogger(__name__)

# Ninja's docs page loads its scripts from another site, so it stays off.
api = NinjaAPI(title="Soft Corners", version="1", docs_url=None)
api.add_router("/account", accounts_router)
api.add_router("/catalog", catalog_router)
api.add_router("/inventory", inventory_router)
api.add_router("/players", stats_router)
api.add_router("/privacy", privacy_router)
api.add_router("/sales", pricing_router)


@api.exception_handler(NotFound)
def not_found(request, error):
    return api.create_response(request, {"detail": str(error)}, status=404)


@api.exception_handler(Refused)
def refused(request, error):
    return api.create_response(request, {"detail": str(error)}, status=409)


@api.exception_handler(Unavailable)
def unavailable(request, error):
    logger.error("%s %s: %s", request.method, request.path, error)
    return api.create_response(request, {"detail": "Something this needs is not answering."}, status=503)


class Hello(Schema):
    message: str


@api.get("/hello", response=Hello, operation_id="hello")
def hello(request):
    # No query here, so a health check can call this without waking the database.
    return {"message": "Hello from the Soft Corners API"}
