# Matching spike (SP2) — findings

Investigation into **cross-site product matching** for the price-comparison product. Same
methodology as SP1: evidence first, then the design.

## 1. Identity exposure per site (what each site gives us)

| Site | EAN | MPN | Brand | Site SKU | Notes |
| --- | --- | --- | --- | --- | --- |
| dartel (VTEX API) | ✅ `items[].ean` | ✅ `productReference` | ✅ | ✅ | richest source |
| sonepar (Checkbuy API) | ❌ | ✅ `pdmParticulars["PART NUMBER"]` | ✅ | ✅ (`id`) | top-level `code` is **internal**, not the MPN |
| vitelenergia (Magento 2) | `gtin` field exists but empty | ❌ | `manufacturer` = internal id only | ✅ | GraphQL exposes `gtin`/`manufacturer` but not filled/usable |
| tecnored (Magento) | ❌ (HTML) | ❌ | ❌ | ✅ | only sku in HTML |
| rhona (legacy) | ❌ | ❌ | ❌ | ❌ | only the visible name |

## 2. Key discovery — there are two "code" namespaces

- dartel `productReference` = the **manufacturer MPN** (e.g. `40120103` Gewiss).
- sonepar `code` = Sonepar's **internal code** (`TE92580`, `TI66942`) — **NOT** the MPN.
- sonepar's real MPN is buried in `pdmParticulars` as **`PART NUMBER`** (e.g. `GV2P32`, `GZ1E07`).

So the user's hypothesis ("there is probably a unique id code") is **partially true**: the MPN
exists, but under different fields per site, and is **absent on Magento/rhona**.

## 3. Cross-site overlap is sparse (evidence)

Joined **300 sonepar** vs **411 dartel** product identities on `brand + MPN`: **0 overlaps**.

Interpretation: the two distributors' catalogs barely intersect in random samples. This does **not**
mean the tool is useless — it means matching must be **search-driven**, not bulk-join:

> Given a product on site A, **query site B** for it (by MPN/EAN/name) — rather than pre-computing
> joins over two full catalogs.

This is how real price-comparison engines work.

## 4. Consequence — tiered, search-driven matching

| Tier | Key | Works between | Verdict |
| --- | --- | --- | --- |
| T1 | EAN | dartel ↔ any site exposing EAN | strongest, but only dartel exposes it today |
| T2 | brand + MPN | dartel ↔ sonepar | works when both carry the product; MPN field differs per site |
| T3 | normalized name + key attributes | all sites | workhorse for Magento/rhona and as cross-check |
| T4 | embedding similarity + LLM judge | all sites | only on low-confidence T3 pairs (bounded cost) |

**Where the LLM earns its cost:** extraction did not need it (SP1); **matching does** — for T3/T4
resolution and for judging low-confidence pairs. This is the answer to "maximize precision, keep low
cost": spend the LLM budget on *matching ambiguity*, not on *extraction*.

## 5. What this means for the catalog

Catalog building should extract, per product, the normalized identity
`{brand, mpn, ean, sku, name, attributes}` — not just price. The identity extractor lives in
[`identity.py`](../agents/price_extractor/identity.py), and the sampling/join harness in
[`matching_spike.py`](../scripts/matching_spike.py). Evidence: `data/matching_identity.json`.

## 6. Next for the matcher

1. Build the **search-driven resolver**: for a seed product, query each site's search/API by MPN/EAN
   and by name, then rank candidates with the tiered matcher.
2. Validate on a **small labeled match set** of products the target user actually compares (not
   random samples) — ask them for ~10 products they buy on 2+ sites.
3. Tune the T3/T4 thresholds against that labeled set.
