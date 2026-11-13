"""Sonepar (shop.sonepar.cl): search and prices need a session.

A person logs in once in a real browser (guest account + reCAPTCHA; never automated or bypassed).
From then on the shop's own refresh token keeps the session alive. The reverse-engineered parts
(OAuth endpoint, where the browser keeps the token) are reused from the spike in price-spike/.

    python -m presupuestos.sources.sonepar      open the login window and save the session
"""
import json
import os
import re
import sys
import time
from urllib.parse import quote

import httpx

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(_REPO, "price-spike", "services"), os.path.join(_REPO, "price-spike", "scripts")]
import sonepar_auth      # noqa: E402
import sonepar_login     # noqa: E402

API = sonepar_auth.API_BASE
SESSION = os.path.join(_REPO, "data", "sonepar_session.json")      # holds a token: data/ is gitignored
LOGIN_MINUTES = 15
_token = None


class NotConnected(Exception):
    """No usable session; the message tells the user what to do (shown as is, hence Spanish)."""


def connected():
    return os.path.exists(SESSION)


def _session():
    if not connected():
        raise NotConnected("Sonepar no está conectado: usa «Conectar Sonepar» en la pestaña Fuentes")
    with open(SESSION, encoding="utf-8") as fh:
        return json.load(fh)


def _save(session):
    os.makedirs(os.path.dirname(SESSION), exist_ok=True)
    with open(SESSION, "w", encoding="utf-8") as fh:
        json.dump(session, fh)


def _headers(fresh=False):
    # ponytail: one user, one process; a lock around the refresh if two ever run at once
    global _token
    if fresh or not _token:
        session = _session()
        try:
            token = sonepar_auth.oauth_refresh(session["refresh_token"])
        except httpx.HTTPStatusError:
            raise NotConnected("La sesión de Sonepar venció: vuelve a «Conectar Sonepar» en la pestaña Fuentes")
        # the refresh token changes on every use and the old one dies: save before anything else
        _save({**session, "refresh_token": token.get("refresh_token") or session["refresh_token"]})
        _token = token["access_token"]
    return {"Authorization": f"Bearer {_token}"}


def api(http, path, **params):
    """GET on the shop API with the session; one retry with a new access token when it has expired."""
    try:
        return http.get(API + path, params=params, headers=_headers()).json()
    except httpx.HTTPStatusError as e:
        if e.response.status_code != 401:
            raise
        return http.get(API + path, params=params, headers=_headers(fresh=True)).json()


def _listing(p, price=None):
    price = price or p.get("price") or {}
    return {
        "code": p["code"],                       # Sonepar's own code (TI27100), not the manufacturer's
        "mpn": next((x["value"] for x in p.get("pdmParticulars") or [] if x.get("id") == "PART NUMBER"), None),
        "ean": None, "name": p["name"], "brand": (p.get("brand") or {}).get("description"),
        "url": f'https://shop.sonepar.cl/products/{p["id"]}/{p["code"]}/{quote(p["name"].replace(" ", "_"))}',
        "price": price.get("value") if price.get("hasPrice") else None,      # net: this shop shows prices + IVA
        "unit": p.get("unit"), "available": (p.get("stock") or 0) > 0,
    }


def _details(http, product_id):
    """One product with its price and the manufacturer's part number."""
    data = api(http, "products/client/details", client=_session()["client_id"], product=product_id,
               searchIdSonepar="").get("data")
    return _listing(data) if data else None


def _find(http, query):
    s = _session()
    return api(http, "products/client/search/sonepar", client=s["client_id"], limit=20, skip=0,
               text=query)["data"]["products"]


def search(http, base, query):
    # search results come without prices; one more request prices them all
    found = _find(http, query)
    if not found:
        return []
    s = _session()
    prices = api(http, "products/pricing", client=s["client_id"], user=s["user_id"],
                 products=";".join(str(p["id"]) for p in found))["data"]
    prices = {p["id"]: p["price"] for p in prices}
    return [_listing(p, prices.get(p["id"])) for p in found]


def by_code(http, base, code):
    hit = next((p for p in _find(http, code) if p["code"].upper() == code.upper()), None)
    return hit and _details(http, hit["id"])


def by_url(http, base, url):
    m = re.search(r"/products/(\d+)", url)
    return m and _details(http, m.group(1))


def detail(http, listing):
    """Search results lack the manufacturer's part number; the product details have it."""
    return {**listing, **(by_url(http, None, listing["url"]) or {})}


def login():
    """Open a real browser on the login page and wait for a person to log in. True when a session was saved."""
    from playwright.sync_api import sync_playwright

    found, since = {}, None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(sonepar_login.LOGIN_URL)
        deadline = time.time() + LOGIN_MINUTES * 60
        while time.time() < deadline and not page.is_closed():
            try:
                storage = {"localStorage": page.evaluate("() => ({...localStorage})"),
                           "sessionStorage": page.evaluate("() => ({...sessionStorage})")}
            except Exception:           # the page was navigating; look again in a moment
                storage = {}
            if storage and sonepar_login.detect_auth(storage):
                found = sonepar_login.extract_fields(storage)
                if found["refresh_token"] and found["client_id"]:
                    since = since or time.time()
                    if found["user_id"] or time.time() - since > 20:      # the user id shows up a little later
                        break
            time.sleep(2)
        browser.close()
    if not (found.get("refresh_token") and found.get("client_id")):
        return False
    _save({k: found[k] for k in ("refresh_token", "client_id", "user_id")})
    return True


if __name__ == "__main__":
    print("Se abrió una ventana de Sonepar: entra como invitado y resuelve el reCAPTCHA. Se cierra sola.")
    ok = login()
    print("Sonepar conectado." if ok else "No se completó el ingreso.")
    sys.exit(0 if ok else 1)
