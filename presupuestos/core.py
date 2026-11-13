"""The few operations the CLI and the web UI share."""
from . import db, sources
from .http import HostBlocked
from .sources.sonepar import NotConnected

PROBE = "cable"      # every electrical supplier sells it; used when nothing is saved for a site yet


def add_code(http, con, site, code):
    listing = sources.by_code(http, site, code)
    if listing:
        db.save(con, listing)
    return listing


def add_url(http, con, url):
    listing = sources.by_url(http, url)
    if listing:
        db.save(con, listing)
    return listing


def refresh_all(http, con):
    """Re-fetch every non-manual listing. Yields (old row, new listing or None, error or None)."""
    for row in db.all_listings(con):
        if row["manual"]:
            continue
        try:
            listing = sources.refetch(http, row)
        except Exception as e:              # one broken site must not stop the others
            yield row, None, f"{type(e).__name__}: {e}"
            continue
        if listing and listing["price"]:
            db.save(con, listing)
            yield row, listing, None
        else:
            yield row, None, "ya no aparece en el sitio"


def check_sites(http, con):
    """One real lookup per supplier, saving nothing. Yields (site, status, detail).

    status: ok | warn (price moved more than 50 %: look before trusting it) | fail | paused
    (the site asked us to wait, or needs a login) | skipped (nothing to test with).
    """
    saved = {}
    for row in db.all_listings(con):
        if not row["manual"]:
            saved.setdefault(row["site"], row)
    for site in sources.SITES:
        row = saved.get(site)
        try:
            if row:
                what, found = f'código {row["code"]}', sources.refetch(http, row)
            elif sources.has_search(site):
                what = f'búsqueda "{PROBE}"'
                found = next((l for l in sources.search(http, site, PROBE) if l["price"]), None)
            else:
                yield site, "skipped", "sin productos guardados con qué probar"
                continue
        except (HostBlocked, NotConnected) as e:
            yield site, "paused", str(e)
            continue
        except Exception as e:
            yield site, "fail", f"{type(e).__name__}: {e}"
            continue
        if not found or not found["price"]:
            yield site, "fail", f"{what}: el sitio respondió, pero sin precio"
        elif row and row["price"] and abs(found["price"] / row["price"] - 1) > 0.5:
            yield site, "warn", f'{what}: el precio pasó de {row["price"]:.0f} a {found["price"]:.0f}'
        else:
            yield site, "ok", f'{what}: $ {found["price"]:,.0f}'.replace(",", ".")
