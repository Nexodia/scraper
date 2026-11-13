"""
Identity extraction for cross-site product matching (Phase 2, SP2).

Produces a normalized identity record per product:
  {brand, mpn, ean, sku, name, site_product_id}

Sources per site (from the matching investigation):
  * dartel (VTEX)     : API search -> productReference (mpn), brand, items[0].ean, name
  * sonepar (Checkbuy): API details -> code (manufacturer-ish), brand.description, name
  * Magento           : HTML/GraphQL -> sku only (brand/ean not reliably exposed) -> name-based
  * rhona (legacy)    : HTML -> name only -> name-based
"""
import re
import unicodedata


def norm_brand(s):
    if not s:
        return ""
    s = str(s).lower()
    s = s.replace("electric", "").replace("eléctric", "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s)


def norm_name(s):
    if not s:
        return ""
    s = str(s).lower()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", " ", s)


def extract_identity_from_vtex(product):
    """product = one dict from the VTEX catalog search API."""
    items = product.get("items") or []
    ean = items[0].get("ean") if items else None
    return {
        "brand": product.get("brand"),
        "mpn": product.get("productReference"),
        "ean": ean,
        "sku": product.get("productId"),
        "name": product.get("productName"),
        "site_product_id": str(product.get("productId")),
    }


def extract_identity_from_sonepar(details):
    """details = data dict from sonepar products/details (anonymous).

    The manufacturer MPN lives in pdmParticulars['PART NUMBER']; the top-level
    `code` field is Sonepar's INTERNAL code, not the universal MPN.
    """
    brand = details.get("brand") or {}
    brand = brand.get("description") if isinstance(brand, dict) else brand
    mpn = None
    for p in details.get("pdmParticulars") or []:
        if isinstance(p, dict) and p.get("id") == "PART NUMBER":
            mpn = p.get("value")
            break
    if not mpn:
        mpn = details.get("code")
    return {
        "brand": brand,
        "mpn": mpn,                  # PART NUMBER (manufacturer part number)
        "ean": None,                 # sonepar does not expose EAN in details
        "sku": details.get("id"),
        "name": details.get("name"),
        "site_product_id": str(details.get("id")),
    }


def extract_identity_from_html(site, html):
    """Best-effort identity from cached HTML (dartel JSON-LD, Magento sku)."""
    import json
    out = {"brand": None, "mpn": None, "ean": None, "sku": None, "name": None,
           "site_product_id": None}
    # JSON-LD (dartel)
    for raw in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html or "", re.S):
        try:
            doc = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for d in (doc if isinstance(doc, list) else [doc]):
            if isinstance(d, dict):
                if isinstance(d.get("brand"), dict):
                    out["brand"] = d["brand"].get("name")
                out["mpn"] = d.get("mpn")
                out["sku"] = d.get("sku")
                out["name"] = d.get("name")
                out["ean"] = d.get("gtin") or d.get("gtin13")
    # Magento sku (JSON or data attribute)
    if not out["sku"]:
        m = re.search(r'"sku"\s*:\s*"([^"]+)"', html or "")
        if m:
            out["sku"] = m.group(1)
    if not out["sku"]:
        m = re.search(r'data-product-sku="([^"]+)"', html or "")
        if m:
            out["sku"] = m.group(1)
    return out


def match_key(i1, i2, mode):
    """Compare two identity records. Returns True if they match under `mode`."""
    if mode == "ean":
        return bool(i1.get("ean")) and i1["ean"] == i2.get("ean")
    if mode == "brand_mpn":
        b1, b2 = norm_brand(i1.get("brand")), norm_brand(i2.get("brand"))
        m1, m2 = (str(i1.get("mpn") or "").strip().upper(),
                  str(i2.get("mpn") or "").strip().upper())
        return bool(m1) and m1 == m2 and (not b1 or not b2 or b1 == b2)
    if mode == "name":
        n1, n2 = norm_name(i1.get("name")), norm_name(i2.get("name"))
        # token-set Jaccard on normalized names
        t1, t2 = set(n1.split()), set(n2.split())
        if not t1 or not t2:
            return False
        return len(t1 & t2) / len(t1 | t2) >= 0.85
    raise ValueError(f"unknown mode {mode}")
