# Instructions for AI agents

This repository holds the **Comparador de precios** (Python package `presupuestos`), a local tool that
finds the same product at Chilean electrical suppliers (Dartel, Rhona, Vitel, Tecnored, Sonepar, Estec and
others), ranks them by price, and builds quotes from the result.

If you were asked to find or compare supplier prices, **run the commands below instead of opening the
supplier websites**. One command returns clean data from every supplier in a few seconds; browsing
the same sites costs far more and gets rate-limited.

## Running it

From the repository root, on Windows:

```
.venv\Scripts\python.exe -m presupuestos.cli --json <command>
```

If `.venv` does not exist, ask the user to run `instalar.bat` once (or use
`price-spike\.venv\Scripts\python.exe`). `--json` goes **before** the command.

| Command | What it does | Network |
| --- | --- | --- |
| `match AM5113` | Finds one manufacturer reference at every supplier, cheapest first | yes |
| `search "disyuntor 2x40A"` | Free-text search at every supplier; add `--site rhona` for one | yes |
| `add rhona 290440050` | Looks up a supplier's own code and saves it to the watchlist | yes |
| `add-url https://...` | Saves a product page from any store that publishes its price as structured data | yes |
| `list` | Everything saved, with the last price seen | no |
| `refresh` | Re-fetches every saved listing (text output only) | yes |
| `verify` | One real lookup per supplier: which ones work today | yes |

Supplier keys for `--site` and `add` are in `presupuestos/sites.json`.

## Output

`match`, `search`, `list`, `add` and `add-url` print one document:

```json
{
 "results": [
  {"supplier": "Dartel", "site": "dartel", "code": "51135402",
   "name": "ENCHUFE HEMBRA 10A MATIX COLOR BLANCO Bticino", "brand": "Bticino",
   "manufacturer_ref": "AM5113", "unit": "Unidad",
   "price_with_iva": 4327, "price_net": 3636, "in_stock": true,
   "url": "https://www.dartel.cl/...", "match": "ref"}
 ],
 "errors": [{"site": "tecnored", "error": "HostBlocked: ..."}]
}
```

- Prices are Chilean pesos per `unit`. **Compare suppliers on `price_with_iva`**: it is already
  normalised, whether the site shows prices with IVA (most) or without (Sonepar).
- `code` is the supplier's own code. `manufacturer_ref` is the maker's reference and is the only
  thing that identifies the same product across suppliers. It is `null` where the supplier does not
  publish it.
- `match` appears only in `match` results:

| `match` | Meaning | How to report it |
| --- | --- | --- |
| `ref` | The supplier publishes exactly this manufacturer reference | Same product |
| `ean` | Same barcode as a `ref` match | Same product |
| `name` | The reference appears in the product name | Probably the same; say it is unconfirmed and check it is not a pack or another colour |
| `unverified` | Only returned with `match --all`; the supplier's search returned it | Do not present as the same product |

- An empty `results` with no `errors` means no supplier has it under that spelling. Try the
  reference as the manufacturer prints it (`124 02`, not `12402`), then `search` by description.
- `verify` prints a list of `{"site", "status", "detail"}` with status `ok`, `warn` (price moved more
  than 50 %), `fail`, `paused` or `skipped`.

## Comparing prices: the usual recipe

1. `--json match <reference>` for each product. Keep `ref` and `ean` results; mention `name` ones separately.
2. Check `unit` before comparing: a metre and a 100 m roll are different listings.
3. Prefer `in_stock: true`. Report the cheapest `price_with_iva`, the supplier and its `code`.
4. Supplier discounts are not in these prices. The user applies them per quote in the app.

## Limits you must respect

- **Run commands one at a time and only for products the user asked about.** Do not loop over long
  lists or whole categories; this is a lookup tool, not a crawler.
- If a site appears in `errors` as `HostBlocked`, it asked for a pause. Report it and move on. Do not
  retry, and do not fetch that site some other way.
- `RobotsDisallowed` means the site's robots.txt forbids that request. Do not work around it.
- `NotConnected` for Sonepar means its session expired. Only a person can log in (there is a
  reCAPTCHA): ask the user to press **Conectar Sonepar** in the app. Never automate or bypass it.
- Tecnored rate-limits quickly; the tool already waits 5 s between its requests. Expect it to be slow.
- Never print, copy or commit `data/` (database, Sonepar session token), any `.env` file, or
  `price-spike/data/realSheets/` (private client workbooks).

## If you change the code

- `presupuestos/` is the product. `price-spike/` is the finished research spike: leave it as is
  (`presupuestos/sources/sonepar.py` imports two of its modules).
- Layout: `sources/` one adapter per platform plus the registry; `http.py` polite client; `match.py`
  matching; `quote.py` quote arithmetic and Excel export; `db.py` SQLite; `core.py` shared operations;
  `app.py` Streamlit screen (Spanish); `cli.py` this command line.
- Code and docs are in English; everything the end user reads is in Spanish.
- Checks that must keep passing, none of which touch the network:
  `python -m presupuestos.quote`, `-m presupuestos.match`, `-m presupuestos.http`,
  `-m presupuestos.sources.generic`.
- When testing the app, set `PRESUPUESTOS_DB` to a scratch file so the user's database is not touched.
- A new supplier usually needs no code: see the source ladder in `PRODUCT_PLAN.md` §0.2.
- Decisions and their evidence are in `PRODUCT_PLAN.md` (product) and `REPORT.md` (spike, ADR-001).
