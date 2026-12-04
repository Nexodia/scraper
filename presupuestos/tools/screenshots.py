"""Screenshots of every tab, taken from the real app on a scratch database with sample data.

    python -m presupuestos.tools.screenshots [output folder]     (default: evidencia/capturas)

Starts its own Streamlit server on port 8767, drives it with headless Chromium (Playwright) and
saves one PNG per tab. The listings are sample data written directly; only the Comparar capture
queries the suppliers live (one comparison of AM5113), unless --offline is given.
"""
import os
import subprocess
import sys
import tempfile
import time

import httpx

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["PRESUPUESTOS_DB"] = os.path.join(tempfile.mkdtemp(), "screens.db")    # before importing db

from presupuestos import db  # noqa: E402

PORT = 8767
LISTINGS = [   # prices as each site showed them on 2026-11-12 (Sonepar without IVA)
    ("dartel", "51135402", "ENCHUFE HEMBRA 10A MATIX COLOR BLANCO", "Bticino", "AM5113", 4327, "Unidad", True, "AM5113"),
    ("rhona", "320170760", "Toma Corriente Blanco 10A", "BTICINO", "AM5113(AM5113C)", 4915, "C/U", True, "AM5113"),
    ("sonepar", "TI27100", "MODULO TOMACORRIENTE 1 MODULO BLANCO", "BTICINO", "AM5113", 4067, "CU", True, "AM5113"),
    ("rhona", "290440050", "Cable RV-K 6 AWG Monoconductor flexible - 0,6/1kV", "COVISA", None, 3814, "MTS", True, None),
    ("tecnored", "2252165", "Cable Aluminio Preensamblado Aislado 3x35+1x50mm2", "Elexor", None, 2813, None, True, None),
    ("vitelenergia", "0302701370", "Interruptor Automatico Tetrapolar 4x63a Curva C 10ka", None, None, 39453, None, True, None),
]
QUOTE = {"tolerance": 0.10, "general": 217260, "discounts": {"Rhona": 0.10, "Dartel": -0.07},
         "partidas": [{"key": "4.1", "title": "Obras complementarias", "labor": 280000},
                      {"key": "4.2", "title": "Tablero general auxiliar", "labor": 195000}],
         "lines": [
             {"partida": "4.1", "description": "CALPE 3×35 + 1×50mm²", "brand": "Elexor", "ref": None, "qty": 30,
              "unit": "m", "supplier": "Tecnored", "code": "2252165", "gross": 2813},
             {"partida": "4.1", "description": "Cable RV-K 6AWG", "brand": "Covisa", "ref": None, "qty": 50,
              "unit": "m", "supplier": "Rhona", "code": "290440050", "gross": 3814},
             {"partida": "4.2", "description": "Disyuntor 4×63A curva C", "brand": None, "ref": None, "qty": 1,
              "unit": "ud", "supplier": "Vitel", "code": "0302701370", "gross": 39453},
             {"partida": "4.2", "description": "Módulo enchufe 10A", "brand": "Bticino", "ref": "AM5113", "qty": 6,
              "unit": "uds", "supplier": "Sonepar", "code": "TI27100", "gross": 4840}]}


def main():
    args = [a for a in sys.argv[1:] if a != "--offline"]
    out = os.path.abspath(args[0] if args else os.path.join(ROOT, "evidencia", "capturas"))
    os.makedirs(out, exist_ok=True)
    con = db.connect()
    for site, code, name, brand, mpn, price, unit, available, product in LISTINGS:
        db.save(con, {"site": site, "code": code, "name": name, "brand": brand, "mpn": mpn, "price": price,
                      "unit": unit, "available": available, "product": product})
    db.save_quote(con, "P795 (ejemplo)", QUOTE)

    server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "presupuestos/app.py", "--server.address",
                               "localhost", "--server.headless", "true", f"--server.port={PORT}"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                if httpx.get(f"http://localhost:{PORT}/_stcore/health", timeout=2).text == "ok":
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            page = p.chromium.launch().new_page(viewport={"width": 1440, "height": 900}, locale="es-CL")
            page.goto(f"http://localhost:{PORT}")
            page.get_by_role("tab", name="Comparar").wait_for()

            def shot(name):
                page.wait_for_timeout(1500)
                assert page.locator("[data-testid=stException]").count() == 0, f"exception on {name}"
                page.screenshot(path=os.path.join(out, f"{name}.png"), full_page=True)
                print(os.path.join(out, f"{name}.png"))

            if "--offline" not in sys.argv:
                page.get_by_label("Referencia del fabricante, tal como la escribe el fabricante").fill("AM5113")
                page.get_by_role("button", name="Comparar proveedores").click()
                page.get_by_text("Guardar como un mismo producto").wait_for(timeout=180_000)   # polite = slow
                page.set_viewport_size({"width": 1440, "height": 1000})
            shot("1_comparar")
            for tab, name in [("Productos", "2_productos"), ("Agregar", "3_agregar")]:
                page.get_by_role("tab", name=tab).click()
                shot(name)
            page.get_by_role("tab", name="Presupuesto").click()
            page.locator("[data-testid=stSelectbox]:visible").first.click()
            page.get_by_role("option", name="P795 (ejemplo)").click()
            page.get_by_text("Descargar Excel").wait_for()
            page.set_viewport_size({"width": 1440, "height": 2100})       # the whole quote in one image
            shot("4_presupuesto")
            page.set_viewport_size({"width": 1440, "height": 900})
            page.get_by_role("tab", name="Fuentes").click()
            shot("5_fuentes")
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
