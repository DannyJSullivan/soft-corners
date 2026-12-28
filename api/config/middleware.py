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
