"""rhona.cl (legacy CMS): the search results page already carries SKU, price and unit."""
import re

from selectolax.lexbor import LexborHTMLParser


def new_code(code):
    """Rhona moved from 6-digit codes (321776) to 9-digit ones (320170760): AABBCC -> AA0BB0CC0."""
    return f"{code[:2]}0{code[2:4]}0{code[4:]}0" if re.fullmatch(r"\d{6}", code) else code


def _text(node):
    return re.sub(r"\s+", " ", node.text()).strip() if node is not None else ""


def parse(html):
    out = []
    for b in LexborHTMLParser(html).css("div.blockProducto"):
        link = b.css_first("div.titulo a")
        sku = re.search(r"SKU:\s*(\S+)", _text(b.css_first("div.idRhona")))
        price = re.search(r"\$\s*([\d.]+)\s*([\w/]+)?", _text(b.css_first("div.valor")))
        if link is None or not sku:
            continue
        out.append({
            "code": sku.group(1), "mpn": None, "ean": None,
            "name": " ".join(filter(None, [link.attributes.get("title"), _text(b.css_first("span.descripcion"))])),
            "brand": _text(b.css_first("div.marca")) or None,
            "url": link.attributes.get("href"),
            "price": float(price.group(1).replace(".", "")) if price else None,
            "unit": price.group(2) if price else None,
            "available": "Agregar" in _text(b.css_first("div.boton")),
        })
    return out


def search(http, base, query):
    return parse(http.get(base + "/buscar/", params={"q": query}).text)


def by_code(http, base, code):
    code = new_code(code)
    return next((l for l in search(http, base, code) if l["code"] == code), None)


def detail(http, listing):
    """The product page is the only place with the manufacturer's code: 'Código Fabricante: AM5113(AM5113C)'."""
    m = re.search(r"C[oó]digo Fabricante\s*:\s*([^<|]+)", http.get(listing["url"]).text)
    return {**listing, "mpn": m.group(1).strip() if m else None}
