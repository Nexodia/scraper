"""Magento 2 stores (vitelenergia.com): GraphQL. robots.txt disallows /catalogsearch/, not /graphql."""
import json

_FIELDS = ("items { sku name url_key url_suffix stock_status "
           "price_range { minimum_price { final_price { value } } } }")


def _query(http, base, args):
    r = http.post(base + "/graphql", json={"query": "{ products(%s) { %s } }" % (args, _FIELDS)})
    out = []
    for p in ((r.json().get("data") or {}).get("products") or {}).get("items") or []:
        out.append({
            "code": p["sku"], "mpn": None, "ean": None, "brand": None, "unit": None,
            "name": p["name"],
            "url": f'{base}/{p["url_key"]}{p.get("url_suffix") or ""}',
            "price": round(p["price_range"]["minimum_price"]["final_price"]["value"]),
            "available": p.get("stock_status") == "IN_STOCK",
        })
    return out


def search(http, base, query):
    return _query(http, base, f"search: {json.dumps(query)}, pageSize: 20")


def by_code(http, base, code):
    exact = _query(http, base, "filter: {sku: {eq: %s}}" % json.dumps(code))
    if exact:
        return exact[0]
    # Vitel appended a letter to some SKUs (0705805019 -> 0705805019G); accept that as the same code.
    return next((l for l in search(http, base, code) if l["code"].startswith(code)), None)
