"""
Matching spike (SP2): catalog identity sample + cross-site overlap finder.

Builds small identity samples for dartel (VTEX) and sonepar (Checkbuy API), then joins
them on (brand + mpn/code) to find products present on BOTH sites. The resulting pairs
are the labeled match set that validates the tiered matcher.

This also makes real progress on the catalog: it extracts {brand, mpn, ean, sku, name}
per product from each site.

Usage:
    python scripts/matching_spike.py
Output:
    data/matching_identity.json   (samples + overlaps)
"""
import json
import os
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents"))
sys.path.insert(0, str(ROOT / "services"))

from price_extractor.identity import (  # noqa: E402
    extract_identity_from_sonepar, extract_identity_from_vtex, norm_brand)
from dotenv import load_dotenv  # noqa: E402
import os  # noqa: E402
load_dotenv(ROOT / "agents" / "price_extractor" / ".env")

from sonepar_auth import SoneparClient, API_BASE  # noqa: E402

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36 price-spike/0.1"
SONEPAR_SAMPLE = 300
DARTEL_PER_TERM = 30


def sonepar_sample(client):
    """Pull a sample of sonepar product identities via anonymous details."""
    disc = json.loads((ROOT / "data" / "discovered_urls.json").read_text(encoding="utf-8"))
    ids = []
    all_ids = []
    for u in disc["sonepar"]["product_urls"]:
        m = re.search(r"/products/(\d+)/", u)
        if m and m.group(1) not in all_ids:
            all_ids.append(m.group(1))
    # sample broadly (every Nth) for category diversity, then top up from the front
    step = max(1, len(all_ids) // SONEPAR_SAMPLE)
    ids = all_ids[::step][:SONEPAR_SAMPLE]
    if len(ids) < SONEPAR_SAMPLE:
        for pid in all_ids:
            if pid not in ids:
                ids.append(pid)
            if len(ids) >= SONEPAR_SAMPLE:
                break
    out = []
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=30) as c:
        for pid in ids:
            time.sleep(0.3)  # polite
            try:
                d = c.get(API_BASE + f"products/details?product={pid}").json().get("data", {})
                if d:
                    out.append(extract_identity_from_sonepar(d))
            except Exception:
                continue
    return out


def dartel_sample(terms):
    """Pull dartel product identities via VTEX search by brand/category terms."""
    out = []
    seen = set()
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=30) as c:
        for term in terms:
            r = c.get("https://www.dartel.cl/api/catalog_system/pub/products/search",
                      params={"_from": 0, "_to": DARTEL_PER_TERM, "ft": term})
            if r.status_code not in (200, 206):
                continue
            data = r.json()
            for p in data if isinstance(data, list) else []:
                pid = str(p.get("productId"))
                if pid in seen:
                    continue
                seen.add(pid)
                out.append(extract_identity_from_vtex(p))
            time.sleep(0.5)
    return out


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    print("==> sonepar sample (anonymous details)...")
    sclient = SoneparClient(os.environ["SONEPAR_REFRESH_TOKEN"], os.environ["SONEPAR_CLIENT_ID"],
                            os.environ["SONEPAR_USER_ID"],
                            env_path=str(ROOT / "agents" / "price_extractor" / ".env"))
    sonepar = sonepar_sample(sclient)
    print(f"    {len(sonepar)} products")

    print("==> dartel sample (VTEX search by brand)...")
    terms = ["schneider", "siemens", "legrand", "gewiss", "bticino", "nexans", "abb",
             "cable", "disyuntor", "interruptor", "fusible", "canaleta", "enchufe", "tablero"]
    dartel = dartel_sample(terms)
    print(f"    {len(dartel)} products")

    # ---- join on brand + mpn(code)
    overlaps = []
    sonepar_by_key = {}
    for s in sonepar:
        key = (norm_brand(s.get("brand")), str(s.get("mpn") or "").strip().upper())
        if key[1]:
            sonepar_by_key.setdefault(key, []).append(s)
    for d in dartel:
        key = (norm_brand(d.get("brand")), str(d.get("mpn") or "").strip().upper())
        if key[1] and key in sonepar_by_key:
            for s in sonepar_by_key[key]:
                overlaps.append({"dartel": d, "sonepar": s,
                                 "match_key": "brand+mpn", "note": "same brand + manufacturer code"})

    print(f"\n==> OVERLAPS (brand+mpn == brand+code): {len(overlaps)}")
    for o in overlaps[:30]:
        d, s = o["dartel"], o["sonepar"]
        print(f"  {d['brand']:16s} {d['mpn']:12s} | {d['name'][:38]:38s}  <->  {s['name'][:38]}")

    evidence = {
        "spike": "SP2",
        "method": "catalog identity sample + brand+code join",
        "samples": {"sonepar": len(sonepar), "dartel": len(dartel)},
        "overlaps": overlaps,
        "findings": [
            "dartel exposes ean+mpn+brand via VTEX search; sonepar exposes code+brand via details API (no EAN).",
            "Magento (vitelenergia/tecnored) exposes only site sku; brand/ean not reliably available -> name-based matching needed.",
            "rhona exposes no structured identity -> name/embedding matching needed.",
        ],
    }
    out = ROOT / "data" / "matching_identity.json"
    out.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
