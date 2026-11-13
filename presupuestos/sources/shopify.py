"""Shopify stores (tiendatecnored.cl since Nov 2026): predictive search + product .js.

One Shopify product holds many variants (cable sections, sizes); each variant has its own SKU and
price, so every variant becomes a listing.
"""
MAX_PRODUCTS = 3      # ponytail: each product costs one extra request; raise if searches miss


def _variants(http, base, handle):
    p = http.get(f"{base}/products/{handle}.js").json()
    for v in p["variants"]:
        title = p["title"] if v["title"] == "Default Title" else f'{p["title"]} {v["title"]}'
        yield {
            "code": v.get("sku") or None, "mpn": None, "ean": v.get("barcode") or None,
            "name": title, "brand": p.get("vendor"), "unit": None,
            "url": f'{base}/products/{handle}?variant={v["id"]}',
            "price": v["price"] / 100,           # .js prices are in hundredths
            "available": bool(v.get("available")),
        }


def _iter(http, base, query):
    """Lazy on purpose: by_code stops at the first product that has the SKU, saving requests."""
    r = http.get(base + "/search/suggest.json", params={
        "q": query, "resources[type]": "product", "resources[limit]": MAX_PRODUCTS,
        "resources[options][fields]": "title,variants.sku,variants.title"})
    for p in r.json()["resources"]["results"]["products"][:MAX_PRODUCTS]:
        yield from _variants(http, base, p["handle"])


def search(http, base, query):
    return list(_iter(http, base, query))


def by_code(http, base, code):
    # Searching only the SKU field returns the product with just the variant(s) that matched, price
    # included: one request instead of two or more. Anything ambiguous takes the slower exact path.
    r = http.get(base + "/search/suggest.json", params={
        "q": code, "resources[type]": "product", "resources[limit]": MAX_PRODUCTS,
        "resources[options][fields]": "variants.sku"})
    hits = [(p, v) for p in r.json()["resources"]["results"]["products"] for v in p.get("variants") or []]
    if len(hits) != 1:
        return next((v for v in _iter(http, base, code) if v["code"] == code), None)
    p, v = hits[0]
    return {
        "code": code, "mpn": None, "ean": None, "unit": None, "brand": p.get("vendor"),
        "name": p["title"] if v["title"] == "Default Title" else f'{p["title"]} {v["title"]}',
        "url": f'{base}/products/{p["handle"]}?variant={v["id"]}',
        "price": float(v["price"]),             # search prices are in pesos, .js prices in hundredths
        "available": bool(v.get("available")),
    }
