"""What takes seconds can't use all of the site's threads."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from django.http import HttpResponse

from config.middleware import AT_ONCE, few_at_once


@pytest.mark.parametrize("path", AT_ONCE)
def test_what_is_too_much_is_refused_at_once(rf, path):
    go_on, started = Event(), []

    def slow(request):
        if request.path == path:
            started.append(request)
            go_on.wait(10)
        return HttpResponse()

    ask = few_at_once(slow)
    with ThreadPoolExecutor() as threads:
        waiting = [threads.submit(ask, rf.post(path)) for _ in range(AT_ONCE[path])]
        while len(started) < AT_ONCE[path]:
            pass
        refused = ask(rf.post(path))
        other = ask(rf.get("/api/hello"))
        go_on.set()

    assert (refused.status_code, refused["Retry-After"]) == (429, "5")
    assert other.status_code == 200
    assert {each.result().status_code for each in waiting} == {200}
    assert ask(rf.post(path)).status_code == 200  # there is room again


def test_some_threads_are_always_left():
    assert sum(AT_ONCE.values()) <= 5  # of the 8 in api/Dockerfile


def test_a_place_is_free_again_after_an_error(rf):
    def broken(request):
        raise ValueError

    path, number = next(iter(AT_ONCE.items()))
    ask = few_at_once(broken)
    for _ in range(number + 1):
        with pytest.raises(ValueError):
            ask(rf.post(path))
