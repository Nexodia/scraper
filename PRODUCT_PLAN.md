# Phase 2 — Presupuestador: Product Plan (v2)

Turn the spike's extraction core (SP1) and matching findings (SP2) into a **local tool for building
presupuestos (quotes)** from supplier prices. Not for sale; local use by a non-technical person on
Windows. Draft v2 (2026-11-12) — replaces v1; the teacher's part-3 instructions are still pending.

```
extraction = deterministic-first, per-platform routing   (proven in SP1, ADR-001)
matching   = EAN / brand+MPN / name+attributes → the USER confirms   (SP2: no LLM needed yet)
```

---

## 0. What changed vs v1, and why

| v1                                                                | v2                                                                                                  | Evidence / reason                                                                                 |
| ----------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| Crawl full catalogs, match in bulk                                | **Watchlist / quote builder**: products enter by URL or search; only those listings are refreshed | SP2: **0 overlaps** in 300 sonepar × 411 dartel random samples                             |
| Automatic matching T1–T5 with embeddings + LLM judge             | Rank candidates T1–T3, the**user confirms** (human = judge). LLM judge deferred               | The user reviews every quote line anyway; no labeled match set exists yet to tune a model against |
| Scheduler, catalog build, circuit breaker, health dashboard       | "Actualizar precios" button, polite per-host delay, stop on 403/429, "Verificar sitios" button      | Load is tens to hundreds of URLs, not whole catalogs                                              |
| tecnored = Magento                                                | tecnored =**Shopify**                                                                         | Migrated after SP1 (seen 2026-11-12): robots.txt,`/products.json`, old URLs → `/products/<handle>` |
| Generic price comparison                                          | Use case:**presupuestos** for electrical supplies; these 5 sites are one instance             | User requirement                                                                                  |

The full catalog stays on the roadmap as a **separate branch** (§9) for other use cases.

### 0.1 What the real presupuesto sheets changed (reviewed 2026-11-12)

Five real workbooks (2022–2026, `price-spike/data/realSheets/`, private, gitignored) were parsed into
`data/reference_listings.json`: **541 distinct (supplier, code) listings**: rhona 338, dartel 150,
tecnored 19, vitel 16, plus desimat, estec and pernoval (no adapter yet).

- **A quote line is identified by `Proveedor` + `Código`** (the supplier's own code), not by a URL. So
  "add by supplier code" is the primary entry point; all four public sites resolve a code directly.
- **The author's matching key is the manufacturer reference** (`Marca` + `Línea`/`Referencia`, e.g.
  Bticino `AM5113`, Legrand `407666`). The sheets contain **26 references bought at both Dartel and
  Rhona** at different prices: the first labeled match set (T2 ground truth).
- **Correction to SP2:** Dartel's `productReference` is Dartel's *own* code (`7122559`), not the MPN. The
  MPN is in the VTEX specification `Cod Proveedor` (`A9R71225`), and the EAN is present. SP2's
  "0 overlaps on brand+MPN" join compared the wrong field, so it understates the real overlap.
- **Price convention in the sheets:** the site price is typed as `$Unit c/IVA`, and the quote uses
  `$Unitario = c/IVA ÷ 1,19 × (1 − descuento proveedor)` (Rhona 10 %, Dartel −7 %). The purchase
  sheets then record the real paid price, which can be lower than the quoted one.
- **Quote layout to reproduce in the export:** one sheet per partida (`ítem, Descripción, Marca, Línea,
  Cantidad, Unidad, Proveedor, Código, $Unitario, $Total, $Unit c/IVA`), a 10 % `Tolerancia` line,
  labor, IVA; then a `Compras` sheet consolidated per supplier.
- Rhona changed its codes from 6 to 9 digits (`321776` → `320170760`); the adapter converts old ones.

### 0.2 "What if there is no adapter?" — the source ladder (2026-11-12)

Adding suppliers is a requirement, and not every site will fit an adapter. Each new source takes the
cheapest rung that works; the three extra suppliers in the sheets landed on three different rungs:

| Rung | When                                              | What the user gets                         | Real case                                        |
| ---- | ------------------------------------------------- | ------------------------------------------ | ------------------------------------------------ |
| 1    | Platform already has an adapter (VTEX, Magento, Shopify) | search + add by code + refresh; **config only**, found by `detect` | **Estec** (Magento 2): worked with one line in `sites.json` |
| 2    | Unknown platform, product pages carry JSON-LD / meta price | add by link + refresh, no search (`generic`) | **Pernoval** (PrestaShop): `BRO1772` read from JSON-LD; its search is disallowed by robots.txt |
| 3    | Nothing machine-readable, or no web prices        | manual price, never auto-refreshed         | **Desimat** (HubSpot site)                       |
| 4    | The supplier matters enough                       | a dedicated module (~40 lines, like `rhona.py`) | Rhona; a PrestaShop module if Pernoval grows   |
| 5    | Deterministic fails on a site that matters        | LLM fallback (ADR-001 revisit condition 1) | not needed so far                                |

Sources live in `presupuestos/sites.json` (platform, base URL, `includes_iva`, optional delay) and are
editable from the **Fuentes** tab.

**IVA (answered by the user):** Dartel, Rhona, Vitel and Tecnored show prices with IVA; **Sonepar shows
net + IVA**. The tool stores the price as shown and uses the per-source `includes_iva` flag to derive
c/IVA and neto.

**robots.txt is enforced in code** (`http.py`, `protego`). The stdlib parser was tried first and
wrongly allowed Dartel's `/busca/` and Vitel's `/catalogsearch/`.

---

## 1. Vision and non-goals

**Build:** the user creates a presupuesto (items + quantities). For each item the tool shows the
price on every supplier site that carries it, picks the cheapest available (or the one the user
pins), computes totals, and exports to Excel. Prices are refreshed on demand and history is kept.

**Non-goals for v1:** catalog crawling, scheduled refresh, LLM, multi-user, price alerts, selling.

---

## 2. User flows (Spanish UI)

1. **Agregar por URL**: paste a product URL from any known site; the tool extracts and saves it.
2. **Buscar**: type a name or code; the tool searches every site, ranks the results, and the user
   ticks the ones that are the same product. The ticked listings are grouped into one product.
3. **Buscar en otros sitios**: for a product with one listing, search the other sites by MPN/EAN,
   then by name.
4. **Actualizar precios**: re-fetch every saved listing (polite rate) and store a snapshot.
5. **Presupuesto**: add products with quantity; table product × site; total per site plus the
   "best mix" total; export XLSX.
6. **Conectar Sonepar**: one-time browser login; reconnect when the token expires.
7. **Verificar sitios**: re-extract a small known-good sample per site and show which sites are ok
   or broken.

---

## 3. Architecture

```
presupuestos/              new package at repo root; price-spike/ stays frozen as SP1/SP2 evidence
  sources/
    __init__.py              SITES registry: site key -> platform module (+ config from sites.json)
    vtex.py                  dartel
    magento.py               vitelenergia
    shopify.py               tecnored          (new: platform migration)
    rhona.py                 rhona             (legacy CSS)
    sonepar.py               sonepar           (authenticated API)
  fetch.py                 one httpx client: honest UA, >=1.5 s per host, stop host on 403/429, robots
  extract.py               moved from spike: deterministic.py + guardrails.py + identity.py
  match.py                 T1 EAN · T2 brand+MPN · T3 name tokens + attribute guard
  db.py                    sqlite3 schema + queries
  export.py                XLSX (openpyxl)
  app.py                   Streamlit UI
  cli.py                   add / refresh / check (testing and power users)
instalar.bat               one-time setup (venv, deps, Playwright chromium for the Sonepar login)
iniciar.bat                double-click launcher -> opens the browser
```

**Source interface = two plain functions per platform module** (no class hierarchy):

```python
search(site, query) -> list[Listing]
fetch(site, url)    -> Listing
# Listing = {site, url, sku, name, brand, mpn, ean, price, currency, pack_qty, pack_unit, available, source}
```

`discover()` (sitemap/catalog) is added only in the full-catalog branch.

**Adding a site:** if its platform is already known (VTEX / Magento / Shopify), add one entry to
`sites.json`. Otherwise write a new module following the SP1 onboarding steps: fingerprint the
platform → find the search and price signals → write the module → mini gold set (5 products) → enable
once ≥ 95 %. Shopify is very common in Chile, so the tecnored migration gives us a reusable adapter.

---

## 4. Search and fetch routes per site (robots.txt checked 2026-11-12)

| Site         | Search                                         | Fetch (price)                        | robots.txt note                                                                  |
| ------------ | ---------------------------------------------- | ------------------------------------ | -------------------------------------------------------------------------------- |
| dartel       | VTEX storefront search `/api/io/_v/api/intelligent-search/product_search?query=` (finds manufacturer references; `ft=` only returned packs) | catalog API `fq=alternateIds_RefId:` | `/busca/` (HTML search) is disallowed → use the APIs |
| vitelenergia | `POST /graphql` `products(search:)`        | meta `product:price:amount`        | `/catalogsearch/` is disallowed → use GraphQL                                |
| tecnored     | Shopify `/search/suggest.json`               | `/products/<handle>.js`            | Allows all; **returned 429 after 3 light requests** → strict rate (≥ 3 s) |
| rhona        | `POST /buscar/` (`tx_buscar`)              | CSS `div.precio`                   | Allows all                                                                       |
| sonepar      | API `products/client/search/sonepar?client=&limit=&skip=&text=` (session) | `products/pricing` (batch) and `products/client/details` (session; also gives the manufacturer's PART NUMBER) | shop pages: `/products` allowed, `/login`, `/search` and `/products?*&*` disallowed; the API host has no robots.txt. The tool never loads shop search pages: it calls the API, with the user's own session, once per search the user types |

---

## 5. Matching (v1)

Search returns candidates, ranked and pre-ticked:

| Tier | Rule                                                                  | UI                       |
| ---- | --------------------------------------------------------------------- | ------------------------ |
| T1   | same EAN                                                              | pre-ticked "mismo"       |
| T2   | same MPN (PART NUMBER / productReference) + compatible brand          | pre-ticked "mismo"       |
| T3   | name-token similarity**and** the attribute guard passes         | shown as "probable"      |
| —   | attribute guard fails (e.g. 1.5 mm vs 2.5 mm, metro vs rollo 100 m)   | shown "distinto", unticked |

- **Attribute guard:** numbers with units (`mm`, `mm2`, `A`, `kA`, `W`, `Wp`, `V`, `m`/`mts`) and
  packaging words (`metro`, `rollo`, `caja`) must agree. This is the SP1 metro-vs-rollo lesson.
- **Unit price:** when packaging is parseable ("rollo 100 mts"), also show CLP per unit so metro and
  rollo can be compared, but they are never merged into one product.
- Every confirmation the user makes is stored → it becomes the **labeled match set** that SP2 asked
  for. Later it is used to tune T3 and to evaluate a T4 embedding/LLM judge (a natural SP3).

### 5.1 Matching as built (S2, 2026-11-12)

The sheets match by manufacturer reference, so v1 does exactly that and nothing fuzzier:

| Tier shown to the user      | Rule                                                                                  | Pre-ticked |
| --------------------------- | ------------------------------------------------------------------------------------- | ---------- |
| "mismo código de barras"    | shares its EAN with a listing verified by reference                                   | yes        |
| "misma referencia"          | the site's manufacturer-code field equals the reference (Dartel `Cod Proveedor`, Rhona "Código Fabricante" on the product page) | yes |
| "referencia en el nombre"   | the reference is a whole word in the product name (Vitel, Estec, Tecnored publish no such field) | no |
| "sin verificar"             | the site's search returned it, nothing confirms it; hidden unless asked for            | no         |

References are compared ignoring punctuation, spaces and leading zeros (`AM503/1BN`, `124 02`, `93644-2  BLANCO`).
Rhona costs up to 3 extra page reads per lookup because its code is only on the product page.

**Check against the real sheets** (`cli match-check`, 27 references bought from both Dartel and Rhona):

| Site   | Verified | Missed | Why missed                                                                                   |
| ------ | -------- | ------ | -------------------------------------------------------------------------------------------- |
| Dartel | 24       | 3      | 2 products no longer listed (`12401004`, `93644286`); `45` is a size, not a searchable code |
| Rhona  | 21       | 6      | 2 products no longer listed (MJM lids); `45`; 3 Legrand fuses that Rhona only finds when typed as printed (`124 02`, not `12402`) |

No miss was a wrong product offered as verified. One Dartel hit was a second listing with the same reference
(`AM503/0BN`: `50300202` and the sheet's `97353402`); the user sees both and the cheaper one first.

Deferred from the table above until a real case needs them: name-token similarity (T3), the attribute guard and
unit-price normalisation. A product is a text label shared by listings (`listings.product`), not a table.

---

## 6. Data (SQLite, stdlib `sqlite3`)

```sql
products(id, name, brand, mpn, ean, created_at)                        -- the user's canonical item
listings(id, product_id NULL, site, url UNIQUE, sku, name, brand, mpn, ean,
         pack_qty, pack_unit, last_price, currency, available, last_checked, last_error)
price_snapshots(listing_id, price, available, source, captured_at)     -- history + traceability (R10)
quotes(id, name, client, created_at)
quote_items(quote_id, product_id, qty, pinned_listing_id NULL)
```

Removed from v1: `match_candidates` (a confirmed match = `listings.product_id` is set), `sites` table
(the registry in code is enough), `extraction_logs` (`source` + `last_error` cover R10 for now).

**Excel export:** one sheet per quote: item, qty, price per site, chosen site, subtotal, totals. A
second sheet **"Fuentes"** lists the URL + timestamp + method of every price (traceability).

---

## 7. Politeness and site changes

- Sequential requests per host, fixed delay ≥ 1.5 s (tecnored ≥ 3 s), honest generic User-Agent.
- On **403/429**: leave that host alone for its `Retry-After` time (10 min when it sends none) and show it in
  the UI. Never retry harder. (Until 2026-11-12 the host stayed blocked until the app was restarted, which
  made Tecnored look permanently blocked.) A Tecnored lookup by code is now one request, not two or more.
- `urllib.robotparser` checks every path before it is fetched (cached per run).
- **Drift is real:** tecnored changed platform 11 days after SP1. "Verificar sitios" re-runs a
  5-product sample per site and turns the site red instead of storing a wrong price. The guardrails
  from SP1 (domain allow-list, price format, positive price) stay on every extraction.
- **Sonepar:** reuse `sonepar_login.py` (manual login in a real browser, no CAPTCHA bypass) and
  `sonepar_auth.py` (rotating refresh token, persisted on each use). When refresh fails, the UI shows
  "Reconectar Sonepar".

---

## 8. Packaging for non-technical users

- `instalar.bat` (once): checks for Python, creates `.venv`, installs requirements, installs
  Playwright chromium (only for the Sonepar login).
- `iniciar.bat`: runs `streamlit run presupuestos/app.py`, which opens the browser.
- Data lives in `data/presupuestos.db`; secrets in `.env`, never in the repo.
- Product dependencies: `httpx`, `selectolax`, `streamlit`, `openpyxl`, `playwright`. **Not** google-adk
  (the spike's agent stack is not in the default path, per ADR-001).
- PyInstaller `.exe` only if installing Python turns out to be the blocker.

---

## 9. Roadmap — vertical slices, each usable on its own

| Slice | Delivers                                                                                           | Done when                                                           |
| ----- | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| S0 ✅ | `presupuestos/` package: 4 site adapters (dartel, rhona, vitel, tecnored/Shopify), SQLite, CLI `add <site> <code>`, `search`, `refresh`, `list`, `check` | **done 2026-11-12**: `check` resolves real sheet codes on all 4 sites (sonepar moved to S4) |
| S1 ✅ | Streamlit (`iniciar.bat`): add by code / link / by hand, product list, refresh, price history, basic search, **Fuentes** tab (IVA toggle, add a source) | **done 2026-11-12**: headless run of load, search and refresh passes; forms not yet clicked through by a person |
| S2 ✅ | matcher by manufacturer reference (`presupuestos/match.py`), **Comparar** tab, product label grouping listings, CLI `match` / `match-check` | **done 2026-11-12**: on the 27 references the sheets buy from both Dartel and Rhona, Dartel 24/27 and Rhona 21/27 verified; no wrong match (see §5.1) |
| S3 ✅ | **Presupuesto** tab (partidas, materials, supplier discounts, tolerance, labor, general expenses), add from saved products picking the cheapest supplier after discount, Excel export (summary, one sheet per partida, purchase list) | **done 2026-11-12**: arithmetic reproduces two lines of a real 2026 sheet to the cent (`python -m presupuestos.quote`); headless run of create / add / save passes; not yet used by a person on a real quote |
| S4 ✅ | Sonepar adapter (`sources/sonepar.py`: manual login, rotating token, search, prices, part number), "Conectar Sonepar" button, `instalar.bat` / `iniciar.bat` | **done 2026-11-12**: the user logged in by hand; search, add by code, add by link and matching return live prices (`AM5113` → `TI27100`, $4.067 + IVA); `instalar.bat` built a working `.venv` on this PC. Not tested: a PC without Python, and the button itself (the same login was run from the command line) |
| S5 ✅ | "Verificar sitios" (Fuentes tab and `cli verify`): one real lookup per supplier, saving nothing; flags a price that moved more than 50 %. `--json` output on the command line and `AGENTS.md` so other AI tools query prices through the tool instead of browsing | **done 2026-11-12**: `verify` returned ok for the 7 suppliers with something to test (Desimat skipped: nothing saved). robots.txt is enforced on every request since S1 |
| Later | **full-catalog branch** (`discover()` per platform, sitemaps, scheduler, circuit breaker); T4 judge evaluated on the confirmed-match set; scheduled refresh (Windows Task Scheduler); `.exe`; **Excel with formulas** (today the export holds values, so editing a quantity in Excel does not recalculate), cover letter page, itemised general expenses; **image view in Comparar** (every source already returns an image URL in the response the tool reads, so it is one field per adapter plus an image column or card grid, with no extra requests) | when a use case needs it |

---

## 10. Decisions (candidates for ADR-002+ if the teacher asks for the methodology)

| ID | Decision                                                  | Based on                                    |
| -- | --------------------------------------------------------- | ------------------------------------------- |
| D1 | Watchlist / quote builder over full catalog               | SP2 overlap evidence, use case              |
| D2 | Human-confirmed matching, no LLM in v1                    | SP1 (LLM added no extraction accuracy), SP2 |
| D3 | Streamlit + `.bat` launcher                             | non-technical Windows user                  |
| D4 | SQLite as source of truth, Excel only as export           | history + integrity                         |
| D5 | Sonepar via manual login + refresh grant                  | R8 (no CAPTCHA bypass), SP1                 |
| D6 | Shopify adapter for tecnored                              | observed platform migration (drift)         |

---

## 11. Risks

- **Drift** has already happened once (tecnored). Mitigation: per-platform modules + "Verificar sitios".
- **IVA (19 %)**: B2B sites may show net prices while retail sites show gross. Comparing them
  without normalizing would make a quote wrong. Must be verified per site in S0.
- **Sonepar:** the token expires and guest prices (`CLIENTE GENERICO`) may differ from real client prices.
- **Search quality** varies per site (rhona's search engine is unknown).
- **Rate limits:** tecnored returned 429 after very light probing.
- **Packaging ambiguity** (metro vs rollo) → attribute guard + unit price.
- **Installing Python** is the hardest step for a non-technical user → `instalar.bat`, `.exe` fallback.

---

## 12. Open questions

1. ~~Real products for validation~~ → answered by the real sheets (§0.1).
2. ~~Quote export format~~ → reproduce the sheet layout (§0.1).
3. ~~Net or with IVA per site~~ → answered (§0.2). Still unknown for Estec and Pernoval (default: with IVA).
4. **Vitel:** live prices are a constant ~23,5 % above the October 2026 sheet for 4 of 5 codes. Was the
   sheet using an account/quoted price, or did Vitel raise its list?
5. Sonepar: how long a session lasts is unknown (the spike's one, unused for 11 days, had expired). The tool renews it on every use and asks to reconnect when that fails.
6. ~~Do desimat, estec and pernoval need adapters?~~ → handled by the source ladder (§0.2).
