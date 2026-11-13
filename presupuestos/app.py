"""Local web UI.   streamlit run presupuestos/app.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # so `presupuestos` imports

import pandas as pd
import streamlit as st

from presupuestos import core, db, match, sources
from presupuestos.http import Http

st.set_page_config(page_title="Presupuestos", page_icon="🧾", layout="wide")


@st.cache_resource
def get_http():
    """One client for the whole session, so the per-site delays survive reruns."""
    return Http()


http, con = get_http(), db.connect()


def site_name(key):
    return sources.SITES.get(key, {}).get("name", key)


def table(rows):
    """Listings as the table shown everywhere: site price turned into c/IVA and neto."""
    return pd.DataFrame([{
        "Proveedor": site_name(r["site"]), "Código": r["code"], "Descripción": r["name"], "Marca": r["brand"],
        "Ref. fabricante": r["mpn"], "Unidad": r["unit"],
        "Precio c/IVA": sources.gross(r["site"], r["price"]), "Neto": sources.net(r["site"], r["price"]),
        "Stock": "sí" if r["available"] else "no", "Link": r["url"],
    } for r in rows])


MONEY = {"Precio c/IVA": st.column_config.NumberColumn(format="$ %d"),
         "Neto": st.column_config.NumberColumn(format="$ %d"),
         "Link": st.column_config.LinkColumn(display_text="abrir")}

st.title("Presupuestos")
tab_list, tab_add, tab_search, tab_match, tab_sources = st.tabs(
    ["Productos", "Agregar", "Buscar", "Comparar", "Fuentes"])

# ------------------------------------------------------------------ Productos
with tab_list:
    rows = db.all_listings(con)
    if not rows:
        st.info("Todavía no hay productos. Agrega uno en la pestaña **Agregar** o **Buscar**.")
    else:
        if st.button("Actualizar precios", type="primary"):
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
        cheapest = (df["Producto"] != "") & (df["Precio c/IVA"] == df.groupby("Producto")["Precio c/IVA"].transform("min"))
        df.insert(1, "Más barato", cheapest.map({True: "✔", False: ""}))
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
            if right.button("Quitar este producto"):
                db.delete(con, row["site"], row["code"])
                st.rerun()
        else:
            st.caption("Selecciona una fila para ver el historial de precios.")

# ------------------------------------------------------------------ Agregar
with tab_add:
    by_code, by_url, by_hand = st.columns(3)

    with by_code.form("add_code"):
        st.subheader("Por código")
        site = st.selectbox("Proveedor", [k for k in sources.SITES if sources.has_search(k)], format_func=site_name)
        codes = st.text_area("Códigos del proveedor (uno por línea)", placeholder="290440050")
        if st.form_submit_button("Agregar"):
            for code in filter(None, (c.strip() for c in codes.splitlines())):
                try:
                    found = core.add_code(http, con, site, code)
                except Exception as e:
                    st.error(f"{code}: {type(e).__name__}: {e}")
                    continue
                if found:
                    st.success(f'{found["code"]} · {found["name"]} · $ {sources.gross(site, found["price"]):,.0f}')
                else:
                    st.warning(f"{code}: no existe en {site_name(site)}")

    with by_url.form("add_url"):
        st.subheader("Por link")
        url = st.text_input("Link del producto", placeholder="https://...")
        st.caption("Sirve para cualquier tienda cuya página publique el precio como dato estructurado.")
        if st.form_submit_button("Agregar") and url:
            try:
                found = core.add_url(http, con, url.strip())
            except Exception as e:
                found = None
                st.error(f"{type(e).__name__}: {e}")
            else:
                if found:
                    st.success(f'{site_name(found["site"])} {found["code"]} · {found["name"]}')
                else:
                    st.warning("No encontré el precio en esa página. Puedes ingresarlo a mano.")

    with by_hand.form("add_manual"):
        st.subheader("A mano")
        m_site = st.text_input("Proveedor", placeholder="Desimat")
        m_code = st.text_input("Código")
        m_name = st.text_input("Descripción")
        m_price = st.number_input("Precio c/IVA", min_value=0, step=100)
        m_unit = st.text_input("Unidad", placeholder="uds")
        st.caption("Para proveedores sin precios en la web. No se actualiza solo.")
        if st.form_submit_button("Guardar"):
            if m_site and m_code and m_name and m_price > 0:
                key = next((k for k, c in sources.SITES.items() if c["name"].lower() == m_site.strip().lower()),
                           m_site.strip().lower())
                price = m_price if sources.SITES.get(key, {}).get("includes_iva", True) else m_price / (1 + sources.IVA)
                db.save(con, {"site": key, "code": m_code.strip(), "name": m_name.strip(), "price": price,
                              "unit": m_unit.strip() or None}, manual=True)
                st.success("Guardado.")
            else:
                st.warning("Faltan datos: proveedor, código, descripción y precio.")

# ------------------------------------------------------------------ Buscar
with tab_search:
    searchable = [k for k in sources.SITES if sources.has_search(k)]
    with st.form("search"):
        query = st.text_input("Nombre, código o referencia del fabricante", placeholder="AM5113")
        where = st.multiselect("Proveedores", searchable, default=searchable, format_func=site_name)
        go = st.form_submit_button("Buscar", type="primary")
    if go and query.strip():
        results, bar = [], st.progress(0.0)
        for i, site in enumerate(where, 1):
            bar.progress(i / len(where), text=site_name(site))
            try:
                results += sources.search(http, site, query.strip())
            except Exception as e:
                st.warning(f"{site_name(site)}: {type(e).__name__}: {e}")
        bar.empty()
        st.session_state["results"] = results
    results = st.session_state.get("results", [])
    if results:
        chosen = st.dataframe(table(results), column_config=MONEY, hide_index=True, width="stretch",
                              on_select="rerun", selection_mode="multi-row")
        if st.button("Guardar seleccionados", disabled=not chosen.selection.rows):
            for i in chosen.selection.rows:
                db.save(con, results[i])
            st.success(f"{len(chosen.selection.rows)} productos guardados.")
    elif go:
        st.info("Sin resultados.")

# ------------------------------------------------------------------ Comparar
with tab_match:
    st.caption("Busca la misma referencia del fabricante en todos los proveedores, como en las planillas: "
               "mismo producto, se elige el más barato.")
    with st.form("match"):
        ref = st.text_input("Referencia del fabricante, tal como la escribe el fabricante",
                            placeholder="AM5113 · 407668 · 124 02")
        go_match = st.form_submit_button("Comparar proveedores", type="primary")
    if go_match and ref.strip():
        found, bar = [], st.progress(0.0)
        for i, site in enumerate(searchable, 1):
            bar.progress(i / len(searchable), text=site_name(site))
            try:
                found += match.candidates(http, site, ref.strip())
            except Exception as e:
                st.warning(f"{site_name(site)}: {type(e).__name__}: {e}")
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
            if st.button("Guardar como un mismo producto", disabled=not picked["Guardar"].any()):
                for l, keep in zip(found, picked["Guardar"]):
                    if keep:
                        db.save(con, {**l, "product": label.strip() or st.session_state["match_ref"]})
                st.success(f'{int(picked["Guardar"].sum())} proveedores guardados para "{label}". '
                           "Están en la pestaña Productos.")
    elif go_match:
        st.info("Sin resultados en ningún proveedor.")

# ------------------------------------------------------------------ Fuentes
with tab_sources:
    st.caption("Marca **Precio incluye IVA** según cómo muestra los precios cada tienda. "
               "Si no está marcado, se suma el 19 % al precio del sitio.")
    src = pd.DataFrame([{"Clave": k, "Nombre": c["name"], "Tipo": c["platform"], "Sitio": c["base"],
                         "Precio incluye IVA": c.get("includes_iva", True)} for k, c in sources.SITES.items()])
    edited = st.data_editor(src, hide_index=True, width="stretch",
                            disabled=["Clave", "Tipo", "Sitio"], key="sources_editor")
    if st.button("Guardar cambios"):
        for _, r in edited.iterrows():
            sources.SITES[r["Clave"]].update(name=r["Nombre"], includes_iva=bool(r["Precio incluye IVA"]))
        sources.save_sites()
        st.success("Fuentes guardadas.")

    st.subheader("Agregar una fuente")
    with st.form("new_source"):
        new_url = st.text_input("Dirección de la tienda", placeholder="https://www.tienda.cl")
        new_name = st.text_input("Nombre", placeholder="Tienda")
        if st.form_submit_button("Detectar y agregar") and new_url and new_name:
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
