"""The privacy policy names every cookie."""

from accounts.tests.test_sign_in import ACCOUNT, PASSWORD, Browser, browser, confirm_last  # noqa: F401

POLICY = {"sessionid", "csrftoken"}


def test_the_site_sets_only_the_cookies_that_the_policy_names(browser, monkeypatch):  # noqa: F811
    new, name = "another-long-password", ACCOUNT["username"]
    seen = set()
    request = Browser.request

    def watched(self, **options):
        answer = request(self, **options)
        seen.update(answer.cookies)
        return answer

    monkeypatch.setattr(Browser, "request", watched)
    browser = Browser()
    steps = [
        browser.send("POST", "/signup", ACCOUNT),
        confirm_last(browser),
        browser.send("PUT", "/theme", {"theme": "light"}, under="/api/account"),
        browser.change_password(PASSWORD, new),
        browser.send("DELETE", "/session"),
        browser.send("POST", "/login", {"username": name, "password": PASSWORD}),
        browser.send("POST", "/login", {"username": name, "password": new}),
        browser.get("/api/inventory"),
        browser.get("/api/catalog/search"),
        browser.get("/api/no-such-page"),
        browser.send("POST", "/delete-account", {"password": new}, under="/api/privacy"),
    ]

    assert [step.status_code for step in steps] == [401, 200, 204, 200, 401, 400, 200, 200, 200, 404, 204]
    assert seen == POLICY
