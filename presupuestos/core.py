"""The few operations the CLI and the web UI share."""
from . import db, sources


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
