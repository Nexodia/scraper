"""Build data/reference_listings.json from the real hand-made presupuesto workbooks.

Each material row in those sheets is identified by (supplier, supplier code) and carries the
price the author typed from the supplier's site. That makes them the validation set for the
fetchers: every code should resolve, and recent prices should be close to the live ones.

    python -m presupuestos.tools.build_reference price-spike/data/realSheets
"""
import glob
import json
import os
import re
import sys
import unicodedata

import openpyxl

SUPPLIERS = {"rhona": "rhona", "dartel": "dartel", "tecnored": "tecnored", "vitel": "vitelenergia",
             "desimat": "desimat", "estec": "estec", "pernoval": "pernoval", "sonepar": "sonepar"}


def _key(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9/$]", "", s.lower())


def _code(v):
    if v is None:
        return None
    s = str(v).strip()
    if isinstance(v, float) and v.is_integer():
        s = str(int(v))
    return s if re.fullmatch(r"[A-Za-z0-9.\-]{4,}", s) else None


def _num(v):
    return round(float(v), 2) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def rows_from_sheet(ws):
    cols = None
    for row in ws.iter_rows(values_only=True):
        keys = [_key(c) for c in row]
        if "descripcion" in keys:                       # header row -> remap columns
            cols = {"desc": keys.index("descripcion"), "codes": [], "supplier": None,
                    "brand": None, "ref": None, "gross": None, "net": None, "unit": None}
            for i, k in enumerate(keys):
                if k == "codigo":
                    cols["codes"].append((i, None))
                elif k in SUPPLIERS:                    # older layout: column named after the supplier
                    cols["codes"].append((i, SUPPLIERS[k]))
                elif k == "proveedor":
                    cols["supplier"] = i
                elif k == "marca":
                    cols["brand"] = i
                elif k in ("linea", "referencia") and (cols["ref"] is None or k == "referencia"):
                    cols["ref"] = i
                elif "c/iva" in k and cols["gross"] is None:
                    cols["gross"] = i
                elif k in ("$unitario", "$unit") and cols["net"] is None:
                    cols["net"] = i
                elif k in ("unidad", "unidadglobal") and cols["unit"] is None:
                    cols["unit"] = i
            continue
        if not cols or not row[cols["desc"]]:
            continue
        get = lambda name: row[cols[name]] if cols[name] is not None and cols[name] < len(row) else None
        for i, header_supplier in cols["codes"]:
            code = _code(row[i])
            supplier = header_supplier or SUPPLIERS.get(_key(get("supplier")))
            if code and supplier:
                yield {"supplier": supplier, "code": code, "desc": str(row[cols["desc"]]).strip(),
                       "brand": str(get("brand") or "").strip() or None,
                       "ref": str(get("ref") or "").strip() or None,
                       "unit": str(get("unit") or "").strip("[] ") or None,
                       "gross": _num(get("gross")), "net": _num(get("net"))}


def build(folder):
    out = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.xlsx"))):
        book = os.path.basename(path).split(".")[0]
        year = int(re.search(r"\.(20\d\d)", os.path.basename(path)).group(1))
        for ws in openpyxl.load_workbook(path, data_only=True).worksheets:
            for r in rows_from_sheet(ws):
                item = out.setdefault(f'{r["supplier"]}:{r["code"]}', {
                    "supplier": r["supplier"], "code": r["code"], "desc": r["desc"], "brand": r["brand"],
                    "ref": r["ref"], "unit": r["unit"], "seen": []})
                for f in ("brand", "ref", "unit"):
                    item[f] = item[f] or r[f]
                obs = {"book": book, "year": year, "sheet": ws.title, "gross": r["gross"], "net": r["net"]}
                if obs not in item["seen"]:
                    item["seen"].append(obs)
    return sorted(out.values(), key=lambda x: (x["supplier"], x["code"]))


if __name__ == "__main__":
    items = build(sys.argv[1])
    dest = sys.argv[2] if len(sys.argv) > 2 else "data/reference_listings.json"
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=1)
    by = {}
    for it in items:
        by.setdefault(it["supplier"], []).append(it)
    for s, lst in sorted(by.items()):
        recent = sum(1 for it in lst if any(o["year"] == 2026 and o["gross"] for o in it["seen"]))
        print(f"{s:13} {len(lst):4} codes, {recent:4} with a 2026 site price")
    print(f"wrote {len(items)} listings -> {dest}")
