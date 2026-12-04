"""Local web UI.   streamlit run presupuestos/app.py"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # so `presupuestos` imports

import httpx
import pandas as pd
import streamlit as st

from presupuestos import core, db, match, quote, sources
from presupuestos.http import HostBlocked, Http

st.set_page_config(page_title="Comparador de precios", page_icon=":material/compare_arrows:", layout="wide")


@st.cache_resource
def get_http():
    """One client for the whole session, so the per-site delays survive reruns."""
    return Http()


http, con = get_http(), db.connect()


def site_name(key):
    return sources.SITES.get(key, {}).get("name", key)


def site_key(name):
    """'Rhona' -> 'rhona'; a supplier the tool does not know keeps its name as key."""
    name = str(name or "").strip().lower()
    return next((k for k, c in sources.SITES.items() if c["name"].lower() == name), name)


def rows_of(frame):
    """Edited table -> list of dicts, empty cells as None."""
    return [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in frame.to_dict("records")]


def problem(e):
    """An exception as a sentence the user can act on (adapters already raise Spanish messages)."""
    if isinstance(e, httpx.TimeoutException):
        return "no respondió a tiempo; intenta de nuevo en un momento"
    if isinstance(e, (HostBlocked, sources.sonepar.NotConnected)):
        return str(e)
    return f"{type(e).__name__}: {e}"


def pesos(value):
    """Whole pesos for display; the stored price keeps its decimals."""
    return None if value is None else round(value)


def table(rows):
    """Listings as the table shown everywhere: site price turned into c/IVA and neto."""
    return pd.DataFrame([{
        "Proveedor": site_name(r["site"]), "Código": r["code"], "Descripción": r["name"], "Marca": r["brand"] or "",
        "Ref. fabricante": r["mpn"] or "", "Unidad": r["unit"] or "",
        "Precio c/IVA": pesos(sources.gross(r["site"], r["price"])), "Neto": pesos(sources.net(r["site"], r["price"])),
        "Stock": "sí" if r["available"] else "no", "Link": r["url"],
    } for r in rows])


MONEY = {"Precio c/IVA": st.column_config.NumberColumn(format="localized"),
         "Neto": st.column_config.NumberColumn(format="localized"),
         "Link": st.column_config.LinkColumn(display_text="abrir")}

st.title("Comparador de precios", icon=":material/compare_arrows:")
st.caption("El mismo producto en todos los proveedores, del más barato al más caro. "
           "Lo comparado se guarda, se actualiza y se usa para armar presupuestos.")
tab_match, tab_list, tab_search, tab_add, tab_quote, tab_sources = st.tabs(
    [":material/compare_arrows: Comparar", ":material/inventory_2: Productos", ":material/search: Buscar",
     ":material/add_circle: Agregar", ":material/request_quote: Presupuesto", ":material/storefront: Fuentes"])

# ------------------------------------------------------------------ Productos
with tab_list:
    rows = db.all_listings(con)
    if not rows:
        st.info("Todavía no hay productos. Compara una referencia en **Comparar** o agrega uno en **Agregar**.")
    else:
        if st.button("Actualizar precios", type="primary", icon=":material/refresh:"):
            pending = [r for r in rows if not r["manual"]]
            bar, problems, changed = st.progress(0.0), [], 0
            for i, (row, listing, error) in enumerate(core.refresh_all(http, con), 1):
                bar.progress(i / max(len(pending), 1), text=f'{site_name(row["site"])} {row["code"]}')
                if error:
                    problems.append(f'{site_name(row["site"])} {row["code"]}: {error}')
                elif listing["price"] != row["price"]:
                    changed += 1
            bar.empty()
            st.success(f"{len(pending) - len(problems)} precios actualizados, {changed} cambiaron.")
            for p in problems:
                st.warning(p)
            rows = db.all_listings(con)

        df = table(rows)
        df.insert(0, "Producto", [r["product"] or "" for r in rows])
        stocked = df[(df["Producto"] != "") & (df["Stock"] == "sí")]         # out of stock never wins
        cheapest = stocked["Precio c/IVA"] == stocked.groupby("Producto")["Precio c/IVA"].transform("min")
        df.insert(1, "Más barato", cheapest.reindex(df.index, fill_value=False).map({True: "✔", False: ""}))
        df["Actualizado"] = [("manual · " if r["manual"] else "") + (r["checked_at"] or "")[:16].replace("T", " ")
                             for r in rows]
        picked = st.dataframe(df, column_config=MONEY, hide_index=True, width="stretch",
                              on_select="rerun", selection_mode="single-row")
        if picked.selection.rows:
            row = rows[picked.selection.rows[0]]
            st.subheader(f'{row["name"]} · {site_name(row["site"])} {row["code"]}')
            hist = pd.DataFrame([dict(h) for h in db.history(con, row["site"], row["code"])])
            hist["Precio c/IVA"] = [sources.gross(row["site"], p) for p in hist["price"]]
            hist["Fecha"] = pd.to_datetime(hist["captured_at"])
            left, right = st.columns([3, 1])
            if len(hist) > 1:
                left.line_chart(hist, x="Fecha", y="Precio c/IVA")
            else:
                left.caption("Un solo precio registrado; el gráfico aparece desde la segunda actualización.")
            if right.button("Quitar este producto", icon=":material/delete:"):
                db.delete(con, row["site"], row["code"])
                st.rerun()
        else:
            st.caption("Selecciona una fila para ver el historial de precios. "
                       "✔ marca el proveedor más barato con stock de cada producto.")

# ------------------------------------------------------------------ Agregar
with tab_add:
    by_code, by_url, by_hand = st.columns(3)

    with by_code.form("add_code"):
        st.subheader("Por código", icon=":material/tag:")
        site = st.selectbox("Proveedor", [k for k in sources.SITES if sources.has_search(k)], format_func=site_name)
        codes = st.text_area("Códigos del proveedor (uno por línea)", placeholder="290440050")
        if st.form_submit_button("Agregar"):
            for code in filter(None, (c.strip() for c in codes.splitlines())):
                try:
                    found = core.add_code(http, con, site, code)
                except Exception as e:
                    st.error(f"{code}: {problem(e)}")
                    continue
                if found:
                    st.success(f'{found["code"]} · {found["name"]} · $ {sources.gross(site, found["price"]):,.0f}')
                else:
                    st.warning(f"{code}: no existe en {site_name(site)}")

    with by_url.form("add_url"):
        st.subheader("Por link", icon=":material/link:")
        url = st.text_input("Link del producto", placeholder="https://...")
        st.caption("Sirve para cualquier tienda cuya página publique el precio como dato estructurado.")
        if st.form_submit_button("Agregar") and url:
            try:
                found = core.add_url(http, con, url.strip())
            except Exception as e:
                found = None
                st.error(problem(e))
            else:
                if found:
                    st.success(f'{site_name(found["site"])} {found["code"]} · {found["name"]}')
                else:
                    st.warning("No encontré el precio en esa página. Puedes ingresarlo a mano.")

    with by_hand.form("add_manual"):
        st.subheader("A mano", icon=":material/edit:")
        m_site = st.text_input("Proveedor", placeholder="Desimat")
        m_code = st.text_input("Código")
        m_name = st.text_input("Descripción")
        m_price = st.number_input("Precio c/IVA", min_value=0, step=100)
        m_unit = st.text_input("Unidad", placeholder="uds")
        st.caption("Para proveedores sin precios en la web. No se actualiza solo.")
        if st.form_submit_button("Guardar"):
            if m_site and m_code and m_name and m_price > 0:
                key = site_key(m_site)
                price = m_price if sources.SITES.get(key, {}).get("includes_iva", True) else m_price / (1 + sources.IVA)
                db.save(con, {"site": key, "code": m_code.strip(), "name": m_name.strip(), "price": price,
                              "unit": m_unit.strip() or None}, manual=True)
                st.toast("Guardado.", icon=":material/check_circle:")
            else:
                st.warning("Faltan datos: proveedor, código, descripción y precio.")

# ------------------------------------------------------------------ Buscar
with tab_search:
    searchable = [k for k in sources.SITES if sources.has_search(k)]
    with st.form("search"):
        query = st.text_input("Nombre, código o referencia del fabricante", placeholder="AM5113")
        where = st.multiselect("Proveedores", searchable, default=searchable, format_func=site_name)
        go = st.form_submit_button("Buscar", type="primary", icon=":material/search:")
    if go and query.strip():
        results, bar = [], st.progress(0.0)
        for i, site in enumerate(where, 1):
            bar.progress(i / len(where), text=site_name(site))
            try:
                results += sources.search(http, site, query.strip())
            except Exception as e:
                st.warning(f"{site_name(site)}: {problem(e)}")
        bar.empty()
        st.session_state["results"] = results
    results = st.session_state.get("results", [])
    if results:
        chosen = st.dataframe(table(results), column_config=MONEY, hide_index=True, width="stretch",
                              on_select="rerun", selection_mode="multi-row")
        if st.button("Guardar seleccionados", disabled=not chosen.selection.rows, icon=":material/save:"):
            for i in chosen.selection.rows:
                db.save(con, results[i])
            st.toast(f"{len(chosen.selection.rows)} productos guardados.", icon=":material/check_circle:")
    elif go:
        st.info("Sin resultados.")

# ------------------------------------------------------------------ Comparar
with tab_match:
    st.caption("Busca la misma referencia del fabricante en todos los proveedores, como en las planillas: "
               "mismo producto, se elige el más barato.")
    with st.form("match"):
        ref = st.text_input("Referencia del fabricante, tal como la escribe el fabricante",
                            placeholder="AM5113 · 407668 · 124 02")
        go_match = st.form_submit_button("Comparar proveedores", type="primary", icon=":material/compare_arrows:")
    if go_match and ref.strip():
        found, bar = [], st.progress(0.0)
        for i, site in enumerate(searchable, 1):
            bar.progress(i / len(searchable), text=site_name(site))
            try:
                found += match.candidates(http, site, ref.strip())
            except Exception as e:
                st.warning(f"{site_name(site)}: {problem(e)}")
        bar.empty()
        st.session_state["matches"], st.session_state["match_ref"] = match.link_eans(found), ref.strip()
    found = st.session_state.get("matches", [])
    if found:
        if not st.checkbox("Mostrar también resultados sin verificar"):
            found = [l for l in found if l["match"]]
        if not found:
            st.info("Ningún proveedor publica esa referencia. Revisa los resultados sin verificar.")
        else:
            found = sorted(found, key=lambda l: sources.gross(l["site"], l["price"]))
            view = table(found)
            view.insert(0, "Guardar", [l["match"] in ("ean", "ref") for l in found])
            view.insert(1, "Coincidencia", [match.LABEL[l["match"]] for l in found])
            picked = st.data_editor(view, column_config=MONEY, hide_index=True, width="stretch",
                                    disabled=[c for c in view.columns if c != "Guardar"],
                                    key="match_" + st.session_state["match_ref"])
            st.caption("**Misma referencia**: el proveedor publica ese código de fabricante. "
                       "**Referencia en el nombre**: aparece en la descripción; revisa que no sea un pack u otro color.")
            label = st.text_input("Nombre del producto", value=st.session_state["match_ref"])
            if st.button("Guardar como un mismo producto", disabled=not picked["Guardar"].any(), icon=":material/save:"):
                for l, keep in zip(found, picked["Guardar"]):
                    if keep:
                        db.save(con, {**l, "product": label.strip() or st.session_state["match_ref"]})
                st.success(f'{int(picked["Guardar"].sum())} proveedores guardados para "{label}". '
                           "Están en la pestaña Productos.")
    elif go_match:
        st.info("Sin resultados en ningún proveedor.")

# ------------------------------------------------------------------ Presupuesto
with tab_quote:
    pick, create = st.columns([2, 1])
    with create.form("new_quote", clear_on_submit=True):
        new_name = st.text_input("Nuevo presupuesto", placeholder="P795")
        if st.form_submit_button("Crear", icon=":material/add:") and new_name.strip():
            if new_name.strip() in db.quote_names(con):
                st.warning("Ya existe un presupuesto con ese nombre.")
            else:
                db.save_quote(con, new_name.strip(), quote.new())
                st.session_state["quote_name"] = new_name.strip()
    q_name = pick.selectbox("Presupuesto", db.quote_names(con), key="quote_name", index=None,
                            placeholder="Elige un presupuesto o crea uno nuevo")
    if q_name:
        q, saved_at = db.load_quote(con, q_name)
        version = f"{q_name}_{saved_at}"          # fresh editors after every save, so stale edits never reapply
        keys = [p["key"] for p in q["partidas"]]

        with st.form("quote_form"):
            a, b = st.columns(2)
            tolerance = a.number_input("Tolerancia sobre materiales (%)", 0.0, 100.0, q["tolerance"] * 100, step=1.0)
            general = b.number_input("Gastos generales ($ neto)", 0, None, int(q["general"]), step=1000)
            a, b = st.columns([1, 2])
            a.markdown("**Descuento por proveedor (%)**")
            names = list(dict.fromkeys([c["name"] for c in sources.SITES.values()] + list(q["discounts"])))
            ed_disc = a.data_editor(
                pd.DataFrame({"Proveedor": names, "Descuento %": [quote.discount(q, n) * 100 for n in names]}),
                hide_index=True, num_rows="dynamic", key="disc_" + version)
            a.caption("Negativo = recargo (ej. −7).")
            b.markdown("**Partidas**")
            ed_part = b.data_editor(
                pd.DataFrame(q["partidas"], columns=["key", "title", "labor"]).rename(
                    columns={"key": "Partida", "title": "Título", "labor": "Mano de obra"}),
                hide_index=True, num_rows="dynamic", width="stretch", key="part_" + version,
                column_config={"Mano de obra": st.column_config.NumberColumn(format="localized")})
            st.markdown("**Materiales**")
            cols = {"partida": "Partida", "description": "Descripción", "brand": "Marca", "ref": "Línea",
                    "qty": "Cantidad", "unit": "Unidad", "supplier": "Proveedor", "code": "Código",
                    "gross": "$Unit c/IVA"}
            ed_lines = st.data_editor(
                pd.DataFrame(q["lines"], columns=list(cols)).rename(columns=cols).astype(
                    {"Cantidad": float, "$Unit c/IVA": float, "Partida": str, "Descripción": str, "Marca": str,
                     "Línea": str, "Unidad": str, "Proveedor": str, "Código": str}).replace({"None": "", "nan": ""}),
                hide_index=True, num_rows="dynamic", width="stretch", key="lines_" + version,
                column_config={"Partida": st.column_config.SelectboxColumn(options=keys, required=True),
                               "$Unit c/IVA": st.column_config.NumberColumn(format="localized")})
            st.caption("Agrega filas al final de la tabla. El precio es el del proveedor **con IVA**; "
                       "el presupuesto calcula el neto y aplica el descuento.")
            if st.form_submit_button("Guardar presupuesto", type="primary", icon=":material/save:"):
                q["tolerance"], q["general"] = tolerance / 100, general
                q["discounts"] = {r["Proveedor"]: r["Descuento %"] / 100 for r in rows_of(ed_disc)
                                  if r["Proveedor"] and r["Descuento %"]}
                q["partidas"] = [{"key": str(r["Partida"]).strip(), "title": r["Título"] or "",
                                  "labor": r["Mano de obra"] or 0} for r in rows_of(ed_part) if r["Partida"]]
                back = {v: k for k, v in cols.items()}
                q["lines"] = [{back[k]: v for k, v in r.items()} for r in rows_of(ed_lines) if r["Descripción"]]
                db.save_quote(con, q_name, q)
                st.rerun()

        saved = db.all_listings(con)
        groups = {}
        for r in saved:
            groups.setdefault(r["product"] or f'{site_name(r["site"])} {r["code"]} · {r["name"]}', []).append(r)
        with st.form("quote_add", clear_on_submit=True):
            st.markdown("**Agregar desde Productos**")
            a, b, c = st.columns([4, 1, 1])
            chosen = a.multiselect("Productos guardados", list(groups), placeholder="Elige uno o más")
            where = b.selectbox("Partida", keys)
            qty = c.number_input("Cantidad", 0.0, None, 1.0)
            st.caption("Si un producto está en varios proveedores, se usa el más barato después del descuento.")
            if st.form_submit_button("Agregar al presupuesto", icon=":material/playlist_add:") and chosen and where:
                for label in chosen:
                    pool = [r for r in groups[label] if r["available"]] or groups[label]
                    r = min(pool, key=lambda r: quote.unit_net(sources.gross(r["site"], r["price"]),
                                                               quote.discount(q, site_name(r["site"]))))
                    q["lines"].append({"partida": where, "description": r["name"], "brand": r["brand"],
                                       "ref": r["mpn"], "qty": qty, "unit": r["unit"],
                                       "supplier": site_name(r["site"]), "code": r["code"],
                                       "gross": sources.gross(r["site"], r["price"])})
                db.save_quote(con, q_name, q)
                st.rerun()

        if st.button("Poner los precios actuales de Productos", icon=":material/sync:"):
            now = {(r["site"], r["code"]): sources.gross(r["site"], r["price"]) for r in saved}
            changed = 0
            for l in q["lines"]:
                price = now.get((site_key(l.get("supplier")), l.get("code")))
                if price and price != l.get("gross"):
                    l["gross"], changed = price, changed + 1
            db.save_quote(con, q_name, q)
            st.session_state["quote_note"] = f"{changed} precios cambiaron."
            st.rerun()
        if "quote_note" in st.session_state:
            st.success(st.session_state.pop("quote_note"))

        c = quote.compute(q)
        st.dataframe(pd.DataFrame([{"Partida": p["key"], "Título": p["title"], "Materiales": pesos(p["materials"]),
                                    "Mano de obra": pesos(p["labor"]), "Subtotal": pesos(p["subtotal"])} for p in c["partidas"]]),
                     hide_index=True, width="stretch",
                     column_config={k: st.column_config.NumberColumn(format="localized")
                                    for k in ("Materiales", "Mano de obra", "Subtotal")})
        for box, (label, value) in zip(st.columns(5), [("Subtotal", c["subtotal"]), ("Gastos generales", c["general"]),
                                                       ("Neto", c["net"]), ("IVA", c["iva"]), ("Total", c["total"])]):
            box.metric(label, f"$ {value:,.0f}".replace(",", "."), border=True)
        orphans = [l["description"] for l in q["lines"] if l.get("partida") not in keys]
        if orphans:
            st.warning("Materiales sin partida (no se suman): " + ", ".join(orphans))
        st.download_button("Descargar Excel", quote.to_xlsx(q_name, q), file_name=f"{q_name}.xlsx", type="primary",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           icon=":material/download:")
        with st.expander("Eliminar este presupuesto", icon=":material/delete:"):
            st.caption("No se puede deshacer. Descarga el Excel antes si quieres conservarlo.")
            if st.button(f"Eliminar {q_name}"):
                db.delete_quote(con, q_name)
                del st.session_state["quote_name"]
                st.rerun()

# ------------------------------------------------------------------ Fuentes
with tab_sources:
    st.caption("Marca **Precio incluye IVA** según cómo muestra los precios cada tienda. "
               "Si no está marcado, se suma el 19 % al precio del sitio.")
    src = pd.DataFrame([{"Clave": k, "Nombre": c["name"], "Tipo": c["platform"], "Sitio": c["base"],
                         "Precio incluye IVA": c.get("includes_iva", True)} for k, c in sources.SITES.items()])
    edited = st.data_editor(src, hide_index=True, width="stretch",
                            disabled=["Clave", "Tipo", "Sitio"], key="sources_editor")
    if st.button("Guardar cambios", icon=":material/save:"):
        for _, r in edited.iterrows():
            sources.SITES[r["Clave"]].update(name=r["Nombre"], includes_iva=bool(r["Precio incluye IVA"]))
        sources.save_sites()
        st.toast("Fuentes guardadas.", icon=":material/check_circle:")

    st.subheader("Verificar sitios", icon=":material/fact_check:")
    st.caption("Hace una consulta real a cada proveedor para saber cuáles funcionan hoy. No guarda nada.")
    if st.button("Verificar sitios", icon=":material/fact_check:"):
        icons = {"ok": "✅ Funciona", "warn": "⚠️ Revisar precio", "fail": "❌ Falla", "paused": "⏸️ En pausa",
                 "skipped": "➖ Sin probar"}
        bar, report = st.progress(0.0), []
        for i, (site, status, detail) in enumerate(core.check_sites(http, con), 1):
            bar.progress(i / len(sources.SITES), text=site_name(site))
            report.append({"Proveedor": site_name(site), "Estado": icons[status], "Detalle": detail})
        bar.empty()
        st.dataframe(pd.DataFrame(report), hide_index=True, width="stretch")

    st.subheader("Sonepar", icon=":material/lock:")
    st.caption("Sonepar muestra precios solo con sesión iniciada. "
               + ("Hay una sesión guardada; si deja de funcionar, conéctalo de nuevo."
                  if sources.sonepar.connected() else "Todavía no está conectado."))
    if st.button("Conectar Sonepar", icon=":material/login:"):
        with st.spinner("Se abrió una ventana de Sonepar: entra como invitado y resuelve el reCAPTCHA. "
                        "La ventana se cierra sola al terminar."):
            done = subprocess.run([sys.executable, "-m", "presupuestos.sources.sonepar"],
                                  cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).returncode == 0
        sources.sonepar._token = None                # the next request starts from the new session
        (st.success if done else st.warning)("Sonepar conectado." if done else "No se completó el ingreso.")

    st.subheader("Agregar una fuente", icon=":material/add_business:")
    with st.form("new_source"):
        new_url = st.text_input("Dirección de la tienda", placeholder="https://www.tienda.cl")
        new_name = st.text_input("Nombre", placeholder="Tienda")
        if st.form_submit_button("Detectar y agregar", icon=":material/travel_explore:") and new_url and new_name:
            base = new_url.strip().rstrip("/")
            with st.spinner("Revisando la tienda..."):
                platform = sources.detect(base)
            sources.SITES[new_name.strip().lower().replace(" ", "")] = {
                "name": new_name.strip(), "platform": platform, "base": base, "includes_iva": True}
            sources.save_sites()
            if platform == "generic":
                st.info("Tienda agregada sin buscador: sus productos se agregan **por link** o **a mano**.")
            else:
                st.success(f"Tienda agregada como **{platform}**: se puede buscar y agregar por código.")
            st.rerun()
