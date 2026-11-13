"""Polite HTTP: one client, a fixed delay per host, and a host that answers 403/429 is left alone for a while."""
import time
from urllib.parse import urlparse

import httpx
from protego import Protego

USER_AGENT = "Mozilla/5.0 (compatible; presupuestos-local/0.1; price lookup for quotes)"
DELAY = {"tiendatecnored.cl": 5.0}      # seconds between requests; tecnored answered 429 at 3 s
DEFAULT_DELAY = 1.5
COOLDOWN = 600                          # seconds a host rests after 403/429 when it sends no Retry-After


class HostBlocked(Exception):
    """The site answered 403/429. We leave it alone for a while instead of retrying harder."""


class RobotsDisallowed(Exception):
    """The site's robots.txt does not allow this path."""


class Http:
    def __init__(self):
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=30)
        self.last = {}
        self.blocked = {}               # host -> time.monotonic() when it may be asked again
        self.robots = {}

    def allowed(self, url):
        # protego, not urllib.robotparser: the stdlib parser drops every rule after a blank line
        # (vitelenergia.com) and ignores wildcards (dartel.cl), so it allowed disallowed paths.
        p = urlparse(url)
        if p.hostname not in self.robots:
            try:
                r = self.client.get(f"{p.scheme}://{p.hostname}/robots.txt")
                text = r.text if r.status_code == 200 else ""
            except httpx.HTTPError:
                text = ""
            self.robots[p.hostname] = Protego.parse(text)
        return self.robots[p.hostname].can_fetch(url, USER_AGENT)

    def request(self, method, url, **kw):
        host = urlparse(url).hostname
        rest = self.blocked.get(host, 0) - time.monotonic()
        if rest > 0:                    # the message is shown to the user as is, hence Spanish
            raise HostBlocked(f"{host} pidió una pausa por muchas consultas seguidas; "
                              f"se puede reintentar en {rest / 60:.0f} min")
        if not self.allowed(url):
            raise RobotsDisallowed(url)
        wait = self.last.get(host, 0) + DELAY.get(host, DEFAULT_DELAY) - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            r = self.client.request(method, url, **kw)
        finally:
            self.last[host] = time.monotonic()
        if r.status_code in (403, 429):
            retry = r.headers.get("retry-after", "")
            self.blocked[host] = time.monotonic() + (int(retry) if retry.isdigit() else COOLDOWN)
            raise HostBlocked(f"{host} respondió {r.status_code} (muchas consultas seguidas); se le da una pausa")
        r.raise_for_status()
        return r

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)


if __name__ == "__main__":
    # A 429 must rest the host for Retry-After seconds, send nothing meanwhile, then work again.
    answers = [httpx.Response(200, text=""), httpx.Response(429, headers={"retry-after": "1"}), httpx.Response(200)]
    sent = []
    h = Http()
    h.client = httpx.Client(transport=httpx.MockTransport(lambda req: (sent.append(req.url.path), answers.pop(0))[1]))
    DELAY["shop.test"] = 0
    for expected in (HostBlocked, HostBlocked):
        try:
            h.get("https://shop.test/a")
            raise AssertionError("expected HostBlocked")
        except expected:
            pass
    assert sent == ["/robots.txt", "/a"], sent          # the second attempt never left the machine
    time.sleep(1.1)
    assert h.get("https://shop.test/a").status_code == 200
    print("http.py ok")
