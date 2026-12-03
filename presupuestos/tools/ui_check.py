"""Headless run of the Presupuesto tab on a scratch database (no network).

    python -m presupuestos.tools.ui_check

Creates a quote, adds a product saved at two suppliers (the cheaper one after discount must win),
changes the discount so the other supplier wins, saves, checks the totals and deletes the quote.
"""
import os
import sys
import tempfile

os.environ["PRESUPUESTOS_DB"] = os.path.join(tempfile.mkdtemp(), "ui_check.db")   # before importing db

from streamlit.testing.v1 import AppTest  # noqa: E402

from presupuestos import db  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")


def main():
    con = db.connect()
    for site, code, price, unit in [("dartel", "51135402", 4327, "Unidad"), ("rhona", "320170760", 4915, "C/U")]:
        db.save(con, {"site": site, "code": code, "name": "Modulo enchufe 10A", "brand": "Bticino", "mpn": "AM5113",
                      "price": price, "unit": unit, "available": True, "product": "AM5113"})

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    button = lambda label: next(b for b in at.button if b.label == label)

    next(t for t in at.text_input if t.label == "Nuevo presupuesto").set_value("PTEST")
    button("Crear").click()
    at.run()
    assert db.quote_names(con) == ["PTEST"], db.quote_names(con)

    def add_am5113(qty):
        next(m for m in at.multiselect if m.label == "Productos guardados").set_value(["AM5113"])
        next(n for n in at.number_input if n.label == "Cantidad").set_value(qty)
        button("Agregar al presupuesto").click()
        at.run()
        assert not at.exception, at.exception
        return db.load_quote(con, "PTEST")[0]

    q = add_am5113(10.0)
    assert [(l["supplier"], l["qty"]) for l in q["lines"]] == [("Dartel", 10.0)], q["lines"]   # cheapest, no discount

    q["discounts"] = {"Rhona": 0.28}            # with Rhona's discount it becomes the cheaper one
    db.save_quote(con, "PTEST", q)
    at.run()
    q = add_am5113(1.0)
    assert [l["supplier"] for l in q["lines"]] == ["Dartel", "Rhona"], q["lines"]

    button("Guardar presupuesto").click()       # round trip through the editable tables
    at.run()
    assert not at.exception, at.exception
    assert db.load_quote(con, "PTEST")[0]["lines"] == q["lines"]
    total = next(m.value for m in at.metric if m.label == "Total")
    expected = (10 * 4327 / 1.19 + 4915 / 1.19 * 0.72) * 1.10 * 1.19       # tolerance 10 %, then IVA
    assert total == f"$ {expected:,.0f}".replace(",", "."), (total, expected)

    button("Eliminar PTEST").click()
    at.run()
    assert db.quote_names(con) == []
    print(f"ui_check ok (total {total})")


if __name__ == "__main__":
    sys.exit(main())
