"""Where a saved sale was found."""

from urllib.parse import urlsplit


def site_name(url: str) -> str | None:
    """'eBay', or the site's address such as '130point.com'. None = it isn't a link to a web page."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").removeprefix("www.")
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or "." not in host:
        return None
    return "eBay" if "ebay" in host.split(".") else host
