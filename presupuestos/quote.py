"""Quote arithmetic and Excel export, following the hand-made sheets.

A quote is one plain dict (stored as JSON):
    {"tolerance": 0.10, "general": 217260, "discounts": {"Rhona": 0.10, "Dartel": -0.07},
     "partidas": [{"key": "4.1", "title": "Obras complementarias", "labor": 280000}],
     "lines": [{"partida": "4.1", "description": ..., "brand": ..., "ref": ..., "qty": 30, "unit": "m",
                "supplier": "Tecnored", "code": "2252165", "gross": 2813}]}

`gross` is the supplier's price with IVA. The sheets quote  $Unitario = gross / 1.19 x (1 - supplier discount),
add a tolerance percentage over the materials of each partida, then labor, general expenses and IVA.
"""
import io
import re

from openpyxl import Workbook
from openpyxl.styles import Font

IVA = 0.19
HEADER = ["ítem", "Descripción", "Marca", "Línea", "Cantidad", "Unidad", "Proveedor", "Código",
          "$Unitario", "$ Total", None, "$Unit c/IVA"]


def new():
    return {"tolerance": 0.10, "general": 0, "discounts": {},
            "partidas": [{"key": "1", "title": "", "labor": 0}], "lines": []}


def discount(q, supplier):
    wanted = str(supplier or "").strip().lower()
    return next((d for name, d in q["discounts"].items() if name.strip().lower() == wanted), 0) or 0


def unit_net(gross, disc=0):
    return (gross or 0) / (1 + IVA) * (1 - disc)


def _priced(q, lines):
    out = []
    for l in lines:
        unit = unit_net(l.get("gross"), discount(q, l.get("supplier")))
        out.append({**l, "unit_net": unit, "total": (l.get("qty") or 0) * unit})
    return out


def compute(q):
    """Every figure of the quote: priced lines and totals per partida, then the overall totals."""
    partidas = []
    for p in q["partidas"]:
        lines = _priced(q, [l for l in q["lines"] if l.get("partida") == p["key"]])
        items = sum(l["total"] for l in lines)
        tolerance = items * q["tolerance"]
        subtotal = items + tolerance + (p.get("labor") or 0)
        partidas.append({**p, "lines": lines, "items": items, "tolerance": tolerance,
                         "materials": items + tolerance, "labor": p.get("labor") or 0, "subtotal": subtotal,
                         "iva": subtotal * IVA, "total": subtotal * (1 + IVA)})
    subtotal = sum(p["subtotal"] for p in partidas)
    net = subtotal + (q.get("general") or 0)
    return {"partidas": partidas, "subtotal": subtotal, "general": q.get("general") or 0, "net": net,
            "iva": net * IVA, "total": net * (1 + IVA)}


def purchases(q):
    """What to buy: the same supplier code summed across partidas, grouped by supplier."""
    merged = {}
    for i, l in enumerate(q["lines"]):
        key = (str(l.get("supplier") or "").strip().lower(), l["code"]) if l.get("code") else i   # no code: stays apart
        if key in merged:
            merged[key]["qty"] = (merged[key]["qty"] or 0) + (l.get("qty") or 0)
        else:
            merged[key] = dict(l)
    return _priced(q, sorted(merged.values(), key=lambda l: str(l.get("supplier") or "~").lower()))


def _rows(ws, q, lines):
    ws.append([None, "Descuento"])
    for name, d in q["discounts"].items():
        if d:
            ws.append([d, name])
    ws.append([])
    ws.append(HEADER)
    for i, l in enumerate(lines, 1):
        ws.append([f"{i:03d}", l.get("description"), l.get("brand"), l.get("ref"), l.get("qty"), l.get("unit"),
                   l.get("supplier"), l.get("code"), l["unit_net"], l["total"], None, l.get("gross")])


def _style(ws):
    ws.column_dimensions["B"].width = 46
    for col in "CDGHIJL":
        ws.column_dimensions[col].width = 14
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, float) and abs(cell.value) >= 1:
                cell.number_format = "#,##0"
            if cell.value in HEADER[:10] or cell.value in ("Ítem", "Cant.", "Unid.", "$ Unitario"):
                cell.font = Font(bold=True)


def to_xlsx(name, q):
    """The quote as an Excel file (bytes): summary, one sheet per partida, and the purchase list."""
    c = compute(q)
    wb = Workbook()
    ws = wb.active
    ws.title = "Presupuesto"
    ws.append(["Presupuesto", name])
    ws.append([])
    ws.append(["Ítem", "Descripción", "Cant.", "Unid.", "$ Unitario", "$ Total"])
    for p in c["partidas"]:
        ws.append([p["key"], p["title"], 1, "gl", p["subtotal"], p["subtotal"]])
    for label, value in [("Subtotal", c["subtotal"]), ("Gastos Generales", c["general"]), ("Neto", c["net"]),
                         ("IVA", c["iva"]), ("Total", c["total"])]:
        ws.append([None, label, None, None, None, float(value)])
    _style(ws)
    ws.column_dimensions["E"].width = ws.column_dimensions["F"].width = 14

    for p in c["partidas"]:
        ws = wb.create_sheet(re.sub(r"[\[\]:*?/\\]", "-", str(p["key"]))[:31] or "partida")
        _rows(ws, q, p["lines"])
        ws.append([f'{len(p["lines"]) + 1:03d}', "Tolerancia", None, None, None, None, None,
                   q["tolerance"], p["items"], p["tolerance"]])
        ws.append([])
        for label in ("materials", "labor", "subtotal", "iva", "total"):
            title = {"materials": "Materiales", "labor": "Mano de Obra", "subtotal": "Subtotal", "iva": "IVA",
                     "total": "Total"}[label]
            ws.append([None, p["title"] if label == "materials" else None, None, None, None, None, None, None,
                       f'{title} {p["key"]}', float(p[label])])
        _style(ws)

    ws = wb.create_sheet("Compras")
    _rows(ws, q, purchases(q))
    _style(ws)
    # ponytail: values, not formulas, so the tool stays the single place where numbers are computed;
    # write formulas instead if the exported file is going to be edited by hand in Excel.
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


if __name__ == "__main__":
    from openpyxl import load_workbook

    # two lines of a real 2026 sheet: public site prices, its discounts and its rounding
    q = {"tolerance": 0.10, "general": 217260, "discounts": {"Rhona": 0.10, "Dartel": -0.07},
         "partidas": [{"key": "4.1", "title": "Obras complementarias", "labor": 280000},
                      {"key": "4.2", "title": "Tablero", "labor": 0}],
         "lines": [{"partida": "4.1", "description": "CALPE", "qty": 30, "supplier": "Tecnored", "code": "2252165", "gross": 2813},
                   {"partida": "4.1", "description": "Cabeza de servicio", "qty": 2, "supplier": "rhona", "code": "630160080", "gross": 3342},
                   {"partida": "4.2", "description": "Cabeza de servicio", "qty": 3, "supplier": "Rhona", "code": "630160080", "gross": 3342},
                   {"partida": "4.2", "description": "Terminales, cintas", "qty": 1, "gross": 20000}]}
    c = compute(q)
    a, b = c["partidas"][0]["lines"]
    assert (round(a["unit_net"], 2), round(a["total"], 2)) == (2363.87, 70915.97)
    assert (round(b["unit_net"], 2), round(b["total"], 2)) == (2527.56, 5055.13)       # Rhona's 10 % applied
    p = c["partidas"][0]
    assert round(p["subtotal"], 2) == round((70915.966 + 5055.126) * 1.10 + 280000, 2)
    assert abs(c["total"] - (c["subtotal"] + 217260) * 1.19) < 0.01
    assert unit_net(1190, -0.07) == 1070.0                                             # Dartel's surcharge
    buy = purchases(q)
    assert [(l.get("supplier"), l["qty"]) for l in buy] == [("rhona", 5), ("Tecnored", 30), (None, 1)]
    wb = load_workbook(io.BytesIO(to_xlsx("P000", q)))
    assert wb.sheetnames == ["Presupuesto", "4.1", "4.2", "Compras"]
    assert abs(wb["Presupuesto"]["F10"].value - c["total"]) < 0.01 and wb["Presupuesto"]["B10"].value == "Total"
    assert abs(wb["4.1"]["I6"].value - a["unit_net"]) < 0.01 and wb["4.1"]["L6"].value == 2813
    print("quote.py ok")
