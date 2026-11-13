"""VTEX stores (dartel.cl): public catalog APIs. robots.txt disallows /busca/, not the APIs."""
import httpx


def _listing(p, base):
    # the storefront search returns specifications as a list, the catalog API as top-level keys
    specs = {s["name"]: s["values"] for s in p.get("properties") or []}
    spec = lambda k: (p.get(k) or specs.get(k) or [None])[0]
    item = (p.get("items") or [{}])[0]
    offer = ((item.get("sellers") or [{}])[0]).get("commertialOffer") or {}
    return {
        "code": p.get("productReference"),          # the store's own code, NOT the manufacturer's
        "mpn": spec("Cod Proveedor"),
        "ean": item.get("ean") or None,
        "name": spec("Custom Name") or p.get("productName"),
        "brand": p.get("brand"),
        "url": str(httpx.URL(base).join(p.get("link") or "")),
        "price": offer.get("Price") or None,
        "unit": item.get("measurementUnit"),
        "available": bool(offer.get("IsAvailable") or offer.get("AvailableQuantity")),
    }


def _catalog(http, base, params):
    r = http.get(base + "/api/catalog_system/pub/products/search", params=params)
    return [_listing(p, base) for p in r.json()]


def search(http, base, query):
    # The storefront's own search finds a manufacturer reference (AM5113); the catalog `ft` search
    # only returned packs for it. Stores without it fall back to `ft`.
    try:
        r = http.get(base + "/api/io/_v/api/intelligent-search/product_search",
                     params={"query": query, "count": 20})
        return [_listing(p, base) for p in r.json()["products"]]
    except (httpx.HTTPStatusError, KeyError, ValueError):
        return _catalog(http, base, {"ft": query, "_from": 0, "_to": 19})


def by_code(http, base, code):
    return next(iter(_catalog(http, base, {"fq": f"alternateIds_RefId:{code}"})), None)
