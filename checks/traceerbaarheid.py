"""N7: bouwt traceerbaarheid.csv (eis -> paragraaf -> regel -> testcases -> resultaat).

Leest het register, de testcases, de vergelijking en regels/README.md (voor de koppeling eis -> DMN-bestand).
Exitcode 0 = geen lege cellen.
"""
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
R = yaml.safe_load((ROOT / "register/annex1.yaml").read_text(encoding="utf-8"))["eisen"]
C = yaml.safe_load((ROOT / "tests/cases.yaml").read_text(encoding="utf-8"))["cases"]
verg = {r["case"]: r["oordeel"] for r in csv.DictReader((ROOT / "checks/vergelijking.csv").open(encoding="utf-8"))}

# DMN-bestand per eis: zoek in elk .dmn-bestand naar het eis-id (in naam of documentatie)
dmn_per_eis = defaultdict(list)
for f in sorted((ROOT / "regels").glob("*.dmn")):
    tekst = f.read_text(encoding="utf-8")
    for e in R:
        if e["id"] in tekst:
            dmn_per_eis[e["id"]].append(f"regels/{f.name}")

cases_per_eis = defaultdict(list)
for c in C:
    cases_per_eis[c["eis"]].append(c["id"])

rijen, leeg = [], []
for e in R:
    cs = cases_per_eis.get(e["id"], [])
    if e["uitvoerbaar"]:
        regel = "; ".join(dmn_per_eis.get(e["id"], [])) + " | referentie/annex1.py"
        if not dmn_per_eis.get(e["id"]):
            regel = ""
        geslaagd = sum(verg.get(c) == "pass" for c in cs)
        resultaat = f"{geslaagd}/{len(cs)} pass" if cs else ""
        tests = f"{len(cs)} cases ({cs[0]} t/m {cs[-1]})" if cs else ""
    else:
        regel = "niet uitvoerbaar: " + e.get("invulling", "")
        tests = "n.v.t. (niet uitvoerbaar)"
        resultaat = "n.v.t."
    rij = {
        "eis": e["id"], "titel": e["titel"], "type": e["type"],
        "bron_paragraaf": str(e["bron"].get("paragraaf", "")),
        "bron_tabel": str(e["bron"].get("tabel", "") or e.get("gebruikt_limiet_van", "") or "—"),
        "regel": regel, "testcases": tests, "resultaat": resultaat,
    }
    for k, v in rij.items():
        if not v:
            leeg.append(f"{e['id']}.{k}")
    rijen.append(rij)

out = ROOT / "traceerbaarheid.csv"
with out.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rijen[0]))
    w.writeheader()
    w.writerows(rijen)
print(f"{len(rijen)} eisen -> {out.relative_to(ROOT)}")
if leeg:
    print("FAIL — lege cellen:", ", ".join(leeg))
    sys.exit(1)
print("PASS")
