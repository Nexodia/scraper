"""Any store without its own adapter: read one product page through schema.org JSON-LD,
falling back to <meta property="product:price:amount">. This is SP1's A2 method, which reached
100 % wherever structured data existed. It can fetch a known URL but cannot search.
"""
import json
import re
from urllib.parse import urlparse

_JSONLD = re.compile(r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", re.S | re.I)
_META = r'<meta[^>]+property=["\'](?:product|og):%s["\'][^>]+content=["\']([^"\']+)["\']'


def _price(v):
    if v is None:
        return None
    s = str(v).strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):       # "12.990": CLP has no decimals, dots are thousands
        s = s.replace(".", "")
    try:
        p = float(s)
    except ValueError:
        return None
    return p if p > 0 else None


def _products(node):
    """Every schema.org Product inside a JSON-LD document (lists and @graph included)."""
    if isinstance(node, list):
        for n in node:
            yield from _products(n)
    elif isinstance(node, dict):
        types = node.get("@type")
        if "Product" in (types if isinstance(types, list) else [types]):
            yield node
        yield from _products(node.get("@graph") or [])


def _offer(p):
    offers = p.get("offers") or {}
    offers = offers if isinstance(offers, list) else [offers]
    offers += [i for o in offers if isinstance(o, dict) for i in (o.get("offers") or []) if isinstance(i, dict)]
    for o in offers:
        if isinstance(o, dict) and _price(o.get("price") or o.get("lowPrice")):
            return _price(o.get("price") or o.get("lowPrice")), "InStock" in str(o.get("availability"))
    return None, False


def parse(html, url):
    slug = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1][:60]
    for raw in _JSONLD.findall(html):
        try:
            doc = json.loads(raw.strip())
        except json.JSONDecodeError:
            continue
        for p in _products(doc):
            price, available = _offer(p)
            brand = p.get("brand")
            return {
                "code": str(p.get("sku") or p.get("mpn") or slug), "mpn": p.get("mpn") or None,
                "ean": p.get("gtin13") or p.get("gtin") or None, "name": p.get("name"),
                "brand": brand.get("name") if isinstance(brand, dict) else brand,
                "url": url, "price": price, "unit": None, "available": available,
            }
    amount = re.search(_META % "price:amount", html, re.I)
    title = re.search(_META % "title", html, re.I)
    if amount and _price(amount.group(1)):
        return {"code": slug, "mpn": None, "ean": None, "name": title.group(1) if title else slug,
                "brand": None, "url": url, "price": _price(amount.group(1)), "unit": None, "available": True}
    return None


def by_url(http, url):
    return parse(http.get(url).text, url)


if __name__ == "__main__":      # self-check
    page = ('<script type="application/ld+json">{"@graph":[{"@type":"Product","name":"Broca","sku":"BRO1",'
            '"brand":{"name":"SCMC"},"offers":{"price":"2.066","availability":"https://schema.org/InStock"}}]}</script>')
    got = parse(page, "https://x.cl/p/broca.html")
    assert (got["code"], got["price"], got["brand"], got["available"]) == ("BRO1", 2066.0, "SCMC", True), got
    meta = '<meta property="product:price:amount" content="1990.00"><meta property="og:title" content="Cable">'
    assert parse(meta, "https://x.cl/cable.html")["price"] == 1990.0
    assert parse("<html></html>", "https://x.cl/a") is None
    print("generic.py ok")
