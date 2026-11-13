"""Same product at another supplier = same manufacturer reference (how the hand-made sheets do it)."""
import re

from . import sources

DETAIL_MAX = 3      # ponytail: product pages opened per site to read the manufacturer's code; raise if matches are missed
LABEL = {"ean": "mismo código de barras", "ref": "misma referencia", "name": "referencia en el nombre", None: "sin verificar"}
ORDER = ["ean", "ref", "name", None]


def norm(s):
    """Manufacturers and shops print one reference many ways: 'AM503/1BN', '124 02', '012402'."""
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper()).lstrip("0")


def refs(mpn):
    """'AM5113(AM5113C)' -> {'AM5113', 'AM5113C'}.  Shops also write '124 02' (one code) and
    '93644-2  BLANCO' (code + colour), so each part counts both whole and word by word."""
    parts = re.split(r"[(),;|]+", str(mpn or ""))
    return {norm(x) for part in parts for x in [part, *part.split()]} - {""}


def in_name(name, ref):
    """The reference as whole word(s) in a product name: 'PRENSA PAR TMG 180-1 DE 8-2AWG'."""
    chunks = re.findall(r"[A-Z0-9]+", str(ref).upper())
    return bool(chunks) and bool(re.search(
        r"(?<![A-Z0-9])" + r"[\W_]*".join(chunks) + r"(?![A-Z0-9])", str(name or "").upper()))


def tier(listing, ref):
    if norm(ref) in refs(listing.get("mpn")):
        return "ref"
    if len(norm(ref)) >= 4 and in_name(listing.get("name"), ref):
        return "name"
    return None


def candidates(http, site, ref):
    """Search one supplier for a manufacturer reference; every result gets a `match` tier, best first."""
    found = sources.search(http, site, ref)
    for i, l in enumerate(found[:DETAIL_MAX]):
        if any(tier(x, ref) == "ref" for x in found):
            break
        if not l.get("mpn"):
            found[i] = sources.detail(http, l)
    out = [{**l, "match": tier(l, ref)} for l in found if l.get("price")]
    return sorted(out, key=lambda l: (ORDER.index(l["match"]), sources.gross(l["site"], l["price"])))


def link_eans(found):
    """A listing sharing its barcode with a reference match is the same product, whatever its name says."""
    eans = {l["ean"] for l in found if l["match"] == "ref" and l.get("ean")}
    return [{**l, "match": "ean"} if l["match"] != "ref" and l.get("ean") in eans else l for l in found]


if __name__ == "__main__":
    assert refs("AM5113(AM5113C)") == {"AM5113", "AM5113C"} and norm("93021-2") == "930212"
    assert tier({"mpn": "am503/1bn"}, "AM503/1BN") == "ref"
    assert tier({"mpn": "124 02"}, "12402") == "ref" and tier({"mpn": "TMG 180-1"}, "TMG 180-1") == "ref"
    assert tier({"mpn": "93644-2  BLANCO"}, "93644-2") == "ref"
    assert tier({"mpn": "OFAM5113SC", "name": "PACK TOMA x 10"}, "AM5113") is None      # a pack is not the single
    assert tier({"mpn": "93021-2"}, "93021") is None                                    # another length of the same tray
    assert tier({"mpn": None, "name": "Dimmer universal AM5713"}, "AM5113") is None
    assert tier({"mpn": None, "name": "Módulo AM5113 blanco"}, "AM5113") == "name"
    assert tier({"mpn": "367228145", "name": "PRENSA PAR TMG 180-1 DE 8-2AWG ALUM"}, "TMG 180-1") == "name"
    a = {"ean": "1", "match": "ref"}; b = {"ean": "1", "match": None}; c = {"ean": None, "match": None}
    assert [l["match"] for l in link_eans([a, b, c])] == ["ref", "ean", None]
    print("match.py ok")
