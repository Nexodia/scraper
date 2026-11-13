"""SQLite storage: the current state of each listing, every price ever seen, and the quotes."""
import json
import os
import sqlite3
from datetime import datetime

PATH = os.environ.get("PRESUPUESTOS_DB") or os.path.join(   # the variable lets a test use a scratch file
    os.path.dirname(os.path.dirname(__file__)), "data", "presupuestos.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    site TEXT NOT NULL, code TEXT NOT NULL,          -- supplier + the supplier's own code
    url TEXT, name TEXT, brand TEXT, mpn TEXT, ean TEXT, unit TEXT,
    price REAL, available INTEGER, checked_at TEXT,  -- price exactly as the site shows it
    manual INTEGER NOT NULL DEFAULT 0,               -- typed by the user; refresh never touches it
    product TEXT,                                    -- listings sharing this label are the same product
    PRIMARY KEY (site, code)
);
CREATE TABLE IF NOT EXISTS price_snapshots (
    site TEXT NOT NULL, code TEXT NOT NULL, price REAL, available INTEGER, captured_at TEXT NOT NULL
);
"""
# ponytail: a product is just a label shared by listings; a products table when it needs its own fields.
# ponytail: a quote is one JSON document (see quote.py); real tables when quotes need querying across each other.
SCHEMA += "CREATE TABLE IF NOT EXISTS quotes (name TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at TEXT);"


def connect(path=None):
    path = path or PATH                 # read at call time, so a test can point PATH at a scratch file
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if "product" not in [c["name"] for c in con.execute("PRAGMA table_info(listings)")]:
        con.execute("ALTER TABLE listings ADD COLUMN product TEXT")     # databases created before S2
    return con


def save(con, l, manual=False):
    """Insert or update one listing and record a price snapshot.

    A refresh knows less than the first save (no product label, sometimes no manufacturer code),
    so those fields keep their stored value when the new one is empty."""
    now = datetime.now().isoformat(timespec="seconds")
    row = {"url": None, "brand": None, "mpn": None, "ean": None, "unit": None, "product": None, **l,
           "available": int(bool(l.get("available", True))), "manual": int(manual), "now": now}
    con.execute("""
        INSERT INTO listings (site, code, url, name, brand, mpn, ean, unit, price, available, checked_at,
                              manual, product)
        VALUES (:site, :code, :url, :name, :brand, :mpn, :ean, :unit, :price, :available, :now, :manual, :product)
        ON CONFLICT (site, code) DO UPDATE SET url=excluded.url, name=excluded.name, unit=excluded.unit,
            price=excluded.price, available=excluded.available, checked_at=excluded.checked_at,
            manual=excluded.manual, brand=COALESCE(excluded.brand, brand), mpn=COALESCE(excluded.mpn, mpn),
            ean=COALESCE(excluded.ean, ean), product=COALESCE(excluded.product, product)""", row)
    con.execute("INSERT INTO price_snapshots VALUES (:site, :code, :price, :available, :now)", row)
    con.commit()


def all_listings(con):
    return con.execute("SELECT * FROM listings ORDER BY product IS NULL, product, site, code").fetchall()


def history(con, site, code):
    return con.execute("SELECT captured_at, price FROM price_snapshots WHERE site=? AND code=? "
                       "ORDER BY captured_at", (site, code)).fetchall()


def delete(con, site, code):
    con.execute("DELETE FROM listings WHERE site=? AND code=?", (site, code))
    con.execute("DELETE FROM price_snapshots WHERE site=? AND code=?", (site, code))
    con.commit()


def quote_names(con):
    return [r["name"] for r in con.execute("SELECT name FROM quotes ORDER BY updated_at DESC")]


def load_quote(con, name):
    """(quote dict, when it was last saved)"""
    row = con.execute("SELECT data, updated_at FROM quotes WHERE name=?", (name,)).fetchone()
    return json.loads(row["data"]), row["updated_at"]


def save_quote(con, name, q):
    con.execute("INSERT INTO quotes VALUES (?, ?, ?) ON CONFLICT (name) DO UPDATE SET data=excluded.data, "
                "updated_at=excluded.updated_at",
                (name, json.dumps(q, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")))
    con.commit()


def delete_quote(con, name):
    con.execute("DELETE FROM quotes WHERE name=?", (name,))
    con.commit()
