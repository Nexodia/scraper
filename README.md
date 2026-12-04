# Price Extractor — from spike to product

University project in three steps: a DecidArch session that framed the idea as a **price comparator**
for small businesses, then:

1. **Spike investigation** (finished): the different ways to set up a price listing — from classic
   crawlers to agentic functions that verify the extracted data — tested on five real Chilean
   e-commerce sites with distinct technical patterns. It follows the **Spike ADR** methodology and
   ended in ADR-001: a deterministic-first hybrid with per-site routing.
2. **Comparador de precios** (the MVP built on that decision): a local tool, for non-technical users,
   that finds the same product at several electrical suppliers and ranks them by price. What is compared
   is saved and refreshed, and feeds the first validated use case: building quotes (presupuestos) that
   export to Excel. The code lives in the `presupuestos/` package, named after that use case.

## Repository layout

| Path | What it is |
| --- | --- |
| [presupuestos/](./presupuestos/) | **The product.** User guide in Spanish: [presupuestos/README.md](./presupuestos/README.md) |
| [instalar.bat](./instalar.bat), [iniciar.bat](./iniciar.bat) | One-time setup and launcher for Windows |
| [PRODUCT_PLAN.md](./PRODUCT_PLAN.md) | Product plan: scope, findings from real quote sheets, source ladder, matching, roadmap S0–S5 |
| [AGENTS.md](./AGENTS.md) | Instructions for AI agents: how to query prices through the command line instead of browsing |
| [Guia_Spike_ADR.pdf](./Guia_Spike_ADR.pdf) | Methodology guide (Spanish) — requirements to ADR in 20 steps |
| [PLAN.md](./PLAN.md) | Full spike plan: requirements R1–R10, drivers, signals, uncertainties, alternatives A1–A5, phases P0–P5 |
| [REPORT.md](./REPORT.md) | Final spike report: evidence, MCDA, decision ADR-001, traceability |
| [price-spike/](./price-spike/) | The spike's scaffold, site config, gold set and tools. Kept as evidence; the product reuses its Sonepar login code |
| [price-spike/README.md](./price-spike/README.md) | Scaffold-specific details and run instructions |
| [agenticExample/](./agenticExample/) | Teacher's multi-agent reference (`Google ADK` + `MCP` + guardrails); the pattern the spike reused |

## Comparador de precios (the product)

### Run it

1. Install Python from <https://www.python.org/downloads/> with **Add python.exe to PATH** ticked.
2. Double-click `instalar.bat` once. It creates `.venv` and installs the dependencies.
3. Double-click `iniciar.bat`. The screen opens in the browser and is reachable only from this computer.

### What it does

| Tab | Purpose |
| --- | --- |
| Comparar | Find one manufacturer reference at every supplier and group the matches as one product |
| Productos | Saved listings with price with IVA and net, refresh, price history, cheapest in-stock supplier per product |
| Agregar | Add by supplier code, by product link, or by hand |
| Buscar | Search the suppliers and save results |
| Presupuesto | Build a quote (partidas, materials, supplier discounts, tolerance, labor, general expenses) and download it as Excel |
| Fuentes | Suppliers, whether each price includes IVA, site check, Sonepar login, add a new store |

### Suppliers

| Supplier | How it is read | Search |
| --- | --- | --- |
| Dartel | VTEX public APIs | yes |
| Rhona | HTML of its search and product pages | yes |
| Vitel, Estec | Magento 2 GraphQL | yes |
| Tecnored | Shopify search and product JSON (it moved from Magento after the spike) | yes, slowly: it rate-limits |
| Sonepar | Its shop API, with a session a person opens once by logging in (reCAPTCHA is never automated) | yes |
| Pernoval and any other store | Structured data on the product page | no: add by link |
| Stores with no readable prices | Typed by hand | no |

A new store on a known platform needs one entry in [`presupuestos/sites.json`](./presupuestos/sites.json)
and no code; the **Fuentes** tab detects the platform. The reasoning is in
[PRODUCT_PLAN.md §0.2](./PRODUCT_PLAN.md).

### Command line

```powershell
.venv\Scripts\python.exe -m presupuestos.cli match AM5113          # same reference at every supplier
.venv\Scripts\python.exe -m presupuestos.cli search "disyuntor 2x40A"
.venv\Scripts\python.exe -m presupuestos.cli verify                # which suppliers work today
.venv\Scripts\python.exe -m presupuestos.cli --json match AM5113   # JSON, for scripts and AI agents
```

All commands are listed at the top of [`presupuestos/cli.py`](./presupuestos/cli.py).

### How it behaves towards the sites

- One request at a time per site, with a pause between requests (1.5 s; 5 s for Tecnored).
- robots.txt is read and enforced before every request.
- On a 403 or 429 the site is left alone for the time it asks for (10 minutes when it does not say).
- It looks up what the user asks for; it does not crawl catalogs.

### Checks

```powershell
.venv\Scripts\python.exe -m presupuestos.quote            # quote arithmetic and Excel export
.venv\Scripts\python.exe -m presupuestos.match            # reference matching rules
.venv\Scripts\python.exe -m presupuestos.http             # pause after a 429
.venv\Scripts\python.exe -m presupuestos.sources.generic  # structured-data parser
```

## Spike progress briefing

### Phases

| Phase | Goal | Status |
| --- | --- | --- |
| P0 — Scaffold | Project skeleton adapted from the teacher's `devspeed-live` (ADK + MCP + guardrails) | ✅ done |
| P1 — Gold set | 25 product pages (5/site) snapshotted + prices labeled | ✅ 25/25 priced (Sonepar via authenticated guest API) |
| P2 — Deterministic baseline | A1 CSS crawler + A2 JSON-LD/meta, measured vs. gold set | ✅ done (coverage 20/25; 19/20 exact on covered = 95 %) |
| P3 — Browser + APIs | A3 Playwright + Magento/VTEX/Sonepar APIs | ✅ done (browser adds no accuracy; API only needed for Sonepar) |
| P4 — LLM + agentic verifier | A4 LLM fallback + A5 verifier gate (reuses the scaffold) | ✅ done (A4 95% on non-Sonepar; verifier adds 0 accuracy) |
| P5 — Analyze → ADR | Admissibility → MCDA → sensitivity → ADR-001 + traceability | ✅ done (decision A6 hybrid; ADR-001) |

### Site pattern matrix (fingerprinted during P0/P1)

| Site | Platform | Pattern | Extraction strategy |
| --- | --- | --- | --- |
| dartel.cl | VTEX | Structured data + JSON API | JSON-LD (`AggregateOffer`) |
| vitelenergia.com | Magento 2 | Server-rendered + JSON-LD/meta | meta `product:price:amount` |
| rhona.cl | MIPLUS CMS (legacy) | No structured data, jQuery | CSS selectors (visible price) |
| tiendatecnored.cl | Magento | Server-rendered, no sitemap | meta `product:price:amount` |
| shop.sonepar.cl | Custom SPA (Checkbuy) | Shell HTML + internal JSON API | OAuth2 + `products/client/details` |

### Key findings so far

1. **One method cannot cover all patterns.** Each site needed a different discovery route
   (sitemap index, category crawl, homepage links, full sitemap) and a different price signal
   (JSON-LD, meta tag, visible text, authenticated API).
2. **rhona is the classic hard case**: no structured data at all; prices only in visible text
   with `.` as thousands separator.
3. **Sonepar is the restricted case**: the anonymous API returns `"price": {}`; prices are
   client-specific and require OAuth2. The guest login (`grant_type=guest_credentials`) works:
   name + email + branch + reCAPTCHA (manual) → OAuth tokens. The authenticated
   `products/client/details` endpoint returns client-specific prices
   ([`sonepar_auth.py`](./price-spike/services/sonepar_auth.py)). Finding: the guest client is
   `CLIENTE GENERICO` (id `66666666`) and an out-of-stock SKU (`1000113`) returned an empty
   `price` object — prices are per-client and absent for some SKUs.
4. **The gold set is the reference** for evaluating every extraction method in P2–P4. It lives in
   [`price-spike/data/gold_set.draft.json`](./price-spike/data/gold_set.draft.json) with a
   human-review table in [`price-spike/data/gold_set.review.md`](./price-spike/data/gold_set.review.md).
5. **P2 result (deterministic baseline)**: the best deterministic method covers **20/25** URLs and is
   exact on **19/20 covered (95 %)** — 100 % on 4/5 sites but **0 % on Sonepar** (SPA renders prices
   only via the API). One multi-variant product (vitelenergia #4) shows meta-tag ambiguity. Evidence
   in [`price-spike/data/evidence_p2.json`](./price-spike/data/evidence_p2.json).
6. **P3 result (browser + APIs)**: the browser (A3) adds **no accuracy** over deterministic methods
   on these sites — only latency (9.4 s vs 2.6 ms). The official APIs close the gap: VTEX search
   (dartel 100 %), Magento GraphQL (vitelenergia, variant-sensitive), and the authenticated Sonepar
   API (100 %). Full matrix in
   [`price-spike/data/evidence_summary.json`](./price-spike/data/evidence_summary.json).
7. **P4 result (LLM + verifier)**: Gemini flash-lite reaches **19/20 (95 %)** on non-Sonepar — tying,
   not beating, the deterministic methods — and the **agentic verifier adds zero accuracy** (it
   confirmed, rather than caught, the one real ambiguity). LLM also brings quota limits and ~11.5 s
   latency per item. Evidence in [`price-spike/data/evidence_p4.json`](./price-spike/data/evidence_p4.json).
8. **P5 decision (ADR-001)**: adopt a **deterministic-first hybrid** with per-site routing
   (JSON-LD/meta/CSS) plus the authenticated API for Sonepar; LLM only as an optional fallback.
   MCDA score 94.55 (next-best A4 76.6), stable across weight sensitivity. See
   [`price-spike/docs/ADR-001.md`](./price-spike/docs/ADR-001.md) and
   [`price-spike/docs/traceability.md`](./price-spike/docs/traceability.md).

### Alternatives under test (from [PLAN.md](./PLAN.md))

- **A1** classic crawler (CSS/XPath) · **A2** structured data (JSON-LD/meta)
- **A3** headless browser (Playwright) · **A4** LLM extraction
- **A5** agentic extraction + verifier (reuses the teacher's coordinator + guardrails pattern)

## Spike quick start

```powershell
cd price-spike
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1   # creates .venv, installs deps
.\.venv\Scripts\Activate.ps1
python scripts\run_services.py   # terminal 1: MCP scraper service
python scripts\smoke_test.py     # terminal 2: no-LLM verification
```

Sonepar (one-time, requires an account):

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe scripts\sonepar_login.py   # log in manually, press Enter when done
```

## Security

- Secrets live **only** in `.env` (e.g. `GOOGLE_API_KEY`, `SONEPAR_REFRESH_TOKEN`), which is
  gitignored. Never commit it.
- The Sonepar login session dump (`data/sonepar_session.json`) is gitignored.
- Raw page snapshots (`data/raw/`) and logs are gitignored.
- The product's local state lives in the root `data/` folder, which is gitignored as a whole: the
  database (saved products, price history, quotes) and `sonepar_session.json` (a session token).
- The real quote workbooks used as reference (`price-spike/data/realSheets/`) hold client data and
  are gitignored.
- No CAPTCHAs are bypassed; Sonepar login is a manual, human-in-the-loop step.
- The OAuth client id/secret in [`sonepar_auth.py`](./price-spike/services/sonepar_auth.py) are
  **public** values embedded in Sonepar's own JS bundle, not real secrets.
