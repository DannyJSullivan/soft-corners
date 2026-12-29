"""Why a service did nothing. config/api.py turns each one into an answer."""


class NotFound(Exception):
    """There is no such row, or it belongs to someone else. The message must never say which."""


class Refused(Exception):
    """Nothing was changed. The message tells the user why."""


class Unavailable(Exception):
    """An outside service did not do what it was asked. The message is for the log."""
