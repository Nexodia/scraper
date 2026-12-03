"""Run the MVP test plan and record each run as evidence.

    python -m presupuestos.tools.evidence            all tests (P05-P08 need internet)
    python -m presupuestos.tools.evidence --offline  only the tests that do not touch the network

Writes evidencia/RUN-<date>-<time>.md (every test with its full output) and appends one row per test
to evidencia/ejecuciones.csv. Tests run against a scratch database: the user's data is never touched.
A failed or blocked test is recorded as such; nothing here retries until it passes.
"""
import csv
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "evidencia")


def _json(out):
    return json.loads(out[out.index("{"):] if "{" in out else "{}")


def _match_am5113(out):
    found = {r["site"] for r in _json(out).get("results", []) if r.get("match") == "ref"}
    return {"dartel", "rhona", "sonepar"} <= found, f"suppliers verified by reference: {sorted(found)}"


def _verify(out):
    rows = json.loads(out)
    bad = [r["site"] for r in rows if r["status"] == "fail"]
    return not bad, f'{sum(r["status"] == "ok" for r in rows)} ok, failed: {bad or "none"}'


def _match_check(out):
    # The oracle is the real quote sheets: never offer a wrong product as verified, find most pairs.
    lines = [l for l in out.splitlines() if l.strip().startswith(("dartel", "rhona"))]
    counts = {l.split()[0]: int(l.split("sheet's listing")[1].split()[0]) for l in lines}
    return all(n >= 20 for n in counts.values()) and len(counts) == 2, f"sheet's listing found: {counts}"


def _added(out):
    results = _json(out).get("results", [])
    return bool(results and results[0]["price_with_iva"]), (
        f'{results[0]["supplier"]} {results[0]["code"]}: $ {results[0]["price_with_iva"]}' if results else "not found")


OK = lambda out: (True, "self-check passed")

# id, vertical slice / quality requirement, what it shows, command, needs network, oracle
TESTS = [
    ("P01", "VS03", "Quote arithmetic reproduces a real 2026 sheet to the cent; Excel has the expected sheets",
     ["-m", "presupuestos.quote"], False, OK),
    ("P02", "VS02", "Reference matching rules (packs, other lengths and colours are not matches)",
     ["-m", "presupuestos.match"], False, OK),
    ("P03", "NFR01", "After a 429 the site rests and no request leaves the machine meanwhile",
     ["-m", "presupuestos.http"], False, OK),
    ("P04", "VS01", "Structured-data parser for stores without an adapter (add by link)",
     ["-m", "presupuestos.sources.generic"], False, OK),
    ("P05", "VS03", "Presupuesto tab end to end on a scratch database: cheapest after discount, save, totals, delete",
     ["-m", "presupuestos.tools.ui_check"], False, OK),
    ("P06", "VS01", "Add a real supplier code (Rhona 290440050, from a 2026 quote sheet)",
     ["-m", "presupuestos.cli", "--json", "add", "rhona", "290440050"], True, _added),
    ("P07", "VS02, VS04", "Compare AM5113: Dartel, Rhona and Sonepar verified by manufacturer reference",
     ["-m", "presupuestos.cli", "--json", "match", "AM5113"], True, _match_am5113),
    ("P08", "VS02", "The 27 references the sheets bought at both Dartel and Rhona are found again",
     ["-m", "presupuestos.cli", "match-check"], True, _match_check),
    ("P09", "VS05", "Site check: no supplier fails",
     ["-m", "presupuestos.cli", "--json", "verify"], True, _verify),
]


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    offline = "--offline" in sys.argv
    started = datetime.now()
    run_id = "RUN-" + started.strftime("%Y%m%d-%H%M")
    # only tracked files count: untracked course material in the folder does not change the code under test
    commit = _git("rev-parse", "--short", "HEAD") + (" (con cambios sin commit)" if _git("status", "--porcelain", "--untracked-files=no") else "")
    env = {**os.environ, "PRESUPUESTOS_DB": os.path.join(tempfile.mkdtemp(), "evidence.db"),
           "PYTHONIOENCODING": "utf-8", "PYTHONWARNINGS": "ignore"}
    rows, report = [], [f"# {run_id}", "", f"- Fecha: {started:%Y-%m-%d %H:%M}", f"- Commit: {commit}",
                        f"- Equipo: {platform.platform()}, Python {platform.python_version()}",
                        "- Base de datos: temporal (vacía al inicio)", ""]
    for pid, vs, what, argv, network, oracle in TESTS:
        if offline and network:
            continue
        p = subprocess.run([sys.executable, *argv], cwd=ROOT, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=900)
        out = p.stdout.strip()
        try:
            passed, detail = oracle(out) if p.returncode == 0 else (False, f"exit code {p.returncode}")
        except Exception as e:                  # an oracle that cannot read the output is a failed test
            passed, detail = False, f"unreadable output: {type(e).__name__}: {e}"
        result = "APROBADA" if passed else "FALLIDA"
        print(f"{pid} {result:9}{detail}")
        rows.append([run_id, pid, vs, result, detail, commit, f"{started:%Y-%m-%d %H:%M}"])
        stderr = "\n".join(l for l in p.stderr.splitlines() if "ScriptRunContext" not in l).strip()
        report += [f"## {pid} · {vs} · {result}", "", what, "", f"`python {' '.join(argv)}` → {detail}", "",
                   "```", (out + ("\n" + stderr if stderr else ""))[-6000:], "```", ""]
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"{run_id}.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(report))
    path = os.path.join(OUT, "ejecuciones.csv")
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["run", "prueba", "slice", "resultado", "detalle", "commit", "fecha"])
        w.writerows(rows)
    print(f"evidencia/{run_id}.md")


if __name__ == "__main__":
    main()
