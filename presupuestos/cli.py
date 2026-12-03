"""Command line for testing and power use.

    python -m presupuestos.cli add rhona 290440050       look a supplier code up and save it
    python -m presupuestos.cli add-url https://...       save a product page from any site
    python -m presupuestos.cli detect https://tienda.cl  which adapter fits a new store
    python -m presupuestos.cli search "disyuntor 2x40A"  search every site (or --site dartel)
    python -m presupuestos.cli refresh                   re-fetch every saved listing
    python -m presupuestos.cli list                      show what is saved
    python -m presupuestos.cli check 5                   compare N codes per site with the real sheets
    python -m presupuestos.cli match AM5113              the same manufacturer reference at every supplier
    python -m presupuestos.cli match-check               does the matcher find the pairs the real sheets use?
    python -m presupuestos.cli verify                    one real lookup per supplier: which ones work today

--json before the command (search, match, list, add, add-url, verify) prints one JSON document
instead of text, for scripts and LLM agents:   python -m presupuestos.cli --json match AM5113
"""
import argparse
import json
import os
import sys

from . import core, db, match, sources
from .http import HostBlocked, Http
from .sources import SITES, by_code, has_search, search
from .sources.rhona import new_code

REFERENCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "reference_listings.json")


def _line(l):
    price = f'${l["price"]:,.0f}'.replace(",", ".") if l["price"] else "sin precio"
    stock = "" if l["available"] else "  (sin stock)"
    return f'{l["site"]:13}{str(l["code"]):12}{price:>11} {(l["unit"] or ""):8}{(l["name"] or "")[:70]}{stock}'


def _record(l):
    """A listing as agents get it: prices already with and without IVA, whatever the site shows."""
    l = dict(l)
    whole = lambda v: None if v is None else round(v)
    out = {"supplier": SITES.get(l["site"], {}).get("name", l["site"]), "site": l["site"], "code": l["code"],
           "name": l["name"], "brand": l.get("brand"), "manufacturer_ref": l.get("mpn"), "unit": l.get("unit"),
           "price_with_iva": whole(sources.gross(l["site"], l["price"])),
           "price_net": whole(sources.net(l["site"], l["price"])),
           "in_stock": bool(l["available"]), "url": l.get("url")}
    if "match" in l:
        out["match"] = l["match"] or "unverified"
    if l.get("product"):
        out["product"] = l["product"]
    return out


def _emit(args, listings, errors=(), line=_line):
    if args.json:
        print(json.dumps({"results": [_record(l) for l in listings],
                          "errors": [{"site": s, "error": e} for s, e in errors]}, ensure_ascii=False, indent=1))
        return
    for l in listings:
        print(line(l))
    for site, error in errors:
        print(f"{site:13}ERROR {error}")


def cmd_add(args, http, con):
    listing = core.add_code(http, con, args.site, args.code)
    _emit(args, [listing] if listing else [], [] if listing else [(args.site, f"no product with code {args.code}")])


def cmd_add_url(args, http, con):
    listing = core.add_url(http, con, args.url)
    _emit(args, [listing] if listing else [],
          [] if listing else [("url", "no price found on that page (no structured data): add it by hand")])


def cmd_detect(args, http, con):
    print(sources.detect(args.url))


def cmd_search(args, http, con):
    found, errors = [], []
    for site in ([args.site] if args.site else filter(has_search, SITES)):
        try:
            found += search(http, site, args.query)
        except Exception as e:          # one broken site must not hide the others
            errors.append((site, f"{type(e).__name__}: {e}"))
    _emit(args, found, errors)


def cmd_refresh(args, http, con):
    for row, listing, error in core.refresh_all(http, con):
        if error:
            print(f'{row["site"]:13}{row["code"]:12}{error}')
        else:
            was = f'  (antes ${row["price"]:,.0f})'.replace(",", ".") if row["price"] != listing["price"] else ""
            print(_line(listing) + was)


def cmd_list(args, http, con):
    _emit(args, db.all_listings(con), line=lambda row: f'{_line(row)}  {row["checked_at"]}')


def cmd_check(args, http, con):
    """Health check against the hand-made sheets: do codes resolve, are prices near the 2026 ones?"""
    assert new_code("321776") == "320170760" and new_code("290440050") == "290440050"
    with open(REFERENCE, encoding="utf-8") as fh:
        reference = json.load(fh)
    for site in filter(has_search, SITES):
        items = [(it, max((o["gross"] for o in it["seen"] if o["year"] == 2026 and o["gross"]), default=None))
                 for it in reference if it["supplier"] == site]
        items = [(it, gross) for it, gross in items if gross][: args.n]
        found = exact = near = 0
        for it, gross in items:
            try:
                l = by_code(http, site, it["code"])
            except HostBlocked as e:
                print(f"  {site}: BLOCKED ({e}), stopping this site")
                break
            except Exception as e:
                print(f'  {site} {it["code"]}: ERROR {e}')
                continue
            if not l or not l["price"]:
                print(f'  {site} {it["code"]}: NOT FOUND   ({it["desc"][:50]})')
                continue
            found += 1
            diff = l["price"] / gross - 1
            exact += abs(diff) < 0.005
            near += abs(diff) < 0.10
            if abs(diff) >= 0.005:
                print(f'  {site} {it["code"]}: sheet {gross:.0f} -> live {l["price"]:.0f} ({diff:+.0%})  {l["name"][:45]}')
        print(f"{site:13} found {found}/{len(items)} · same price as sheet {exact} · within 10% {near}")


def cmd_match(args, http, con):
    found, errors = [], []
    for site in filter(has_search, SITES):
        try:
            found += match.candidates(http, site, args.ref)
        except Exception as e:
            errors.append((site, f"{type(e).__name__}: {e}"))
    found = [l for l in match.link_eans(found) if l["match"] or args.all]
    found.sort(key=lambda l: sources.gross(l["site"], l["price"]))                # cheapest with IVA first
    _emit(args, found, errors, line=lambda l: f'{match.LABEL[l["match"]]:24}{_line(l)}')


def cmd_verify(args, http, con):
    results = list(core.check_sites(http, con))
    if args.json:
        print(json.dumps([{"site": s, "status": status, "detail": detail} for s, status, detail in results],
                         ensure_ascii=False, indent=1))
        return
    for site, status, detail in results:
        print(f"{site:13}{status:8}{detail}")


def cmd_match_check(args, http, con):
    """Ground truth: references the sheets' author bought from both Dartel and Rhona."""
    with open(REFERENCE, encoding="utf-8") as fh:
        reference = json.load(fh)
    want = {}
    for it in reference:
        if it["ref"] and it["supplier"] in ("dartel", "rhona"):
            want.setdefault(str(it["ref"]).strip(), {}).setdefault(it["supplier"], set()).add(new_code(it["code"]))
    pairs = {ref: sites for ref, sites in want.items() if len(sites) == 2}
    same = dict.fromkeys(("dartel", "rhona"), 0)      # the very listing the sheet used
    other = dict(same)                                  # another listing with the same manufacturer reference
    for ref, sites in pairs.items():
        for site, codes in sites.items():
            try:
                best = next(iter(match.candidates(http, site, ref)), None)
            except Exception as e:
                print(f"  {ref:12}{site:8}ERROR {type(e).__name__}: {e}")
                continue
            verified = bool(best and best["match"] == "ref")
            same[site] += verified and best["code"] in codes
            other[site] += verified and best["code"] not in codes
            if not verified or best["code"] not in codes:
                got = f'{best["code"]} [{match.LABEL[best["match"]]}] mpn={best["mpn"]} {best["name"][:40]}' if best else "nothing"
                print(f"  {ref:12}{site:8}expected {sorted(codes)}, got {got}")
    print(f"{len(pairs)} references")
    for site in same:
        print(f"  {site:8}sheet's listing {same[site]} · other listing, same reference {other[site]} · "
              f"missed {len(pairs) - same[site] - other[site]}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")     # Windows consoles
    ap = argparse.ArgumentParser(prog="presupuestos")
    ap.add_argument("--json", action="store_true", help="print one JSON document instead of text")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("site", choices=SITES); p.add_argument("code")
    p = sub.add_parser("add-url"); p.add_argument("url")
    p = sub.add_parser("detect"); p.add_argument("url")
    p = sub.add_parser("search"); p.add_argument("query"); p.add_argument("--site", choices=SITES)
    sub.add_parser("refresh")
    sub.add_parser("list")
    p = sub.add_parser("check"); p.add_argument("n", type=int, nargs="?", default=5)
    p = sub.add_parser("match"); p.add_argument("ref"); p.add_argument("--all", action="store_true")
    sub.add_parser("match-check")
    sub.add_parser("verify")
    args = ap.parse_args()
    globals()[f"cmd_{args.cmd.replace('-', '_')}"](args, Http(), db.connect())


if __name__ == "__main__":
    main()
