from functools import cache

from django.conf import settings

from integrations.file_storage.r2 import Bucket


@cache
def photo_store() -> Bucket | None:
    """Where the photos of cards are kept. settings.PHOTO_STORE points here."""
    if not settings.R2_PHOTO_BUCKET:
        return None
    return Bucket(settings.R2_ENDPOINT, settings.R2_PHOTO_BUCKET, settings.R2_PHOTO_KEY_ID, settings.R2_PHOTO_SECRET)
