"""The one NinjaAPI. Each feature's router is added here."""

from ninja import NinjaAPI, Schema

# Ninja's docs page loads its scripts from another site, so it stays off.
api = NinjaAPI(title="Soft Corners", version="1", docs_url=None)


class Hello(Schema):
    message: str


@api.get("/hello", response=Hello, operation_id="hello")
def hello(request):
    # No query here, so a health check can call this without waking the database.
    return {"message": "Hello from the Soft Corners API"}
