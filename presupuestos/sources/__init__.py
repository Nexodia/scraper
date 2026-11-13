"""Source registry, read from sites.json.

How a new supplier gets in, cheapest first:
  1. its platform already has an adapter (vtex / magento / shopify) -> one entry in sites.json
     (`detect` finds the platform), with search and lookup by code;
  2. unknown platform but the product pages carry structured data  -> platform "generic":
     add by URL and refresh, no search;
  3. nothing machine-readable (or no web shop at all)              -> manual price, typed by the user;
  4. the supplier matters enough                                   -> write a module like rhona.py
     (or sonepar.py, whose prices sit behind a login a person does once).
"""
import json
import os
from urllib.parse import urlparse

from .. import http as _http
from . import generic, magento, rhona, shopify, sonepar, vtex

IVA = 0.19
PLATFORMS = {"vtex": vtex, "magento": magento, "shopify": shopify, "rhona": rhona, "sonepar": sonepar,
             "generic": generic}
_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sites.json")


def _load():
    with open(_PATH, encoding="utf-8") as fh:
        sites = json.load(fh)
    for cfg in sites.values():
        if cfg.get("delay"):
            _http.DELAY[urlparse(cfg["base"]).hostname] = cfg["delay"]
    return sites


SITES = _load()


def save_sites():
    with open(_PATH, "w", encoding="utf-8") as fh:
        json.dump(SITES, fh, ensure_ascii=False, indent=2)


def _host(url):
    return (urlparse(url).hostname or "").removeprefix("www.")


def _tag(site, listing):
    return listing and {"site": site, **listing}


def has_search(site):
    return site in SITES and SITES[site]["platform"] != "generic"


def by_code(http, site, code):
    """The listing with exactly this supplier code, or None."""
    cfg = SITES[site]
    return _tag(site, PLATFORMS[cfg["platform"]].by_code(http, cfg["base"], str(code).strip()))


def search(http, site, query):
    cfg = SITES[site]
    return [_tag(site, l) for l in PLATFORMS[cfg["platform"]].search(http, cfg["base"], query)]


def detail(http, listing):
    """Fill in what only the product page shows (the manufacturer's code); a no-op for most sites."""
    fill = getattr(PLATFORMS[SITES[listing["site"]]["platform"]], "detail", None)
    return fill(http, listing) if fill else listing


def by_url(http, url):
    """A listing from a product URL on any site; an unknown site is registered as a generic source."""
    site = next((k for k, c in SITES.items() if _host(c["base"]) == _host(url)), None)
    own = site and getattr(PLATFORMS[SITES[site]["platform"]], "by_url", None)
    if own and own is not generic.by_url:        # the page has no readable price; the adapter knows the way
        return _tag(site, own(http, SITES[site]["base"], url))
    found = generic.by_url(http, url)
    if site and has_search(site) and found:
        # Known platform: resolve through its adapter so the code is the supplier's real one.
        for code in filter(None, (found["mpn"], found["code"])):
            exact = by_code(http, site, code)
            if exact:
                return exact
    if found and not site:
        site = _host(url).split(".")[0]
        SITES[site] = {"name": site.capitalize(), "platform": "generic",
                       "base": f"https://{urlparse(url).hostname}", "includes_iva": True}
        save_sites()
    return _tag(site, found)


def refetch(http, row):
    """Current state of a saved listing."""
    if has_search(row["site"]):
        return by_code(http, row["site"], row["code"])
    return _tag(row["site"], generic.by_url(http, row["url"]))


def detect(base):
    """Which adapter fits this store? Three cheap probes, then 'generic'."""
    http = _http.Http()                  # own client: a 403 on a probe must not block the real one
    base = base.rstrip("/")
    probes = {
        "shopify": lambda: "products" in http.get(base + "/products.json", params={"limit": 1}).json(),
        "vtex": lambda: isinstance(http.get(base + "/api/catalog_system/pub/products/search",
                                            params={"_from": 0, "_to": 0}).json(), list),
        "magento": lambda: "products" in (http.post(base + "/graphql", json={
            "query": '{ products(search: "a", pageSize: 1) { total_count } }'}).json().get("data") or {}),
    }
    for platform, probe in probes.items():
        try:
            if probe():
                return platform
        except Exception:
            continue
    return "generic"


def gross(site, price):
    """Price with IVA, whatever the site shows."""
    if price is None:
        return None
    return price if SITES.get(site, {}).get("includes_iva", True) else price * (1 + IVA)


def net(site, price):
    g = gross(site, price)
    return None if g is None else g / (1 + IVA)
