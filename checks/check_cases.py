"""Controle N3: dekking van de testcases.

- elke uitvoerbare eis heeft >= 3 cases
- elke numerieke tabelcel heeft een case op de limiet en net erboven (en net eronder als de limiet > 0)
- case-id's zijn uniek en elke case verwijst naar een bestaande eis en beslissing
"""
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
T = yaml.safe_load((ROOT / "bron/tabellen.yaml").read_text(encoding="utf-8"))
R = {e["id"]: e for e in yaml.safe_load((ROOT / "register/annex1.yaml").read_text(encoding="utf-8"))["eisen"]}
C = yaml.safe_load((ROOT / "tests/cases.yaml").read_text(encoding="utf-8"))["cases"]
fouten = []

ids = [c["id"] for c in C]
if len(ids) != len(set(ids)):
    fouten.append("dubbele case-id's")
for c in C:
    e = R.get(c["eis"])
    if e is None:
        fouten.append(f"{c['id']}: onbekende eis")
    elif e.get("beslissing") != c["beslissing"]:
        fouten.append(f"{c['id']}: beslissing {c['beslissing']} hoort niet bij {c['eis']}")

n = Counter(c["eis"] for c in C)
for eid, e in R.items():
    if e["uitvoerbaar"] and n[eid] < 3:
        fouten.append(f"{eid}: maar {n[eid]} cases")


def waarden(beslissing, sleutel_fn, waarde_veld):
    s = {}
    for c in C:
        if c["beslissing"] == beslissing:
            k = sleutel_fn(c["invoer"])
            if k:
                s.setdefault(k, set()).add(c["invoer"].get(waarde_veld))
    return s


DEELTJES = {"rust_0_5": ("rust", "0.5"), "operatie_0_5": ("operatie", "0.5"),
            "rust_5_0": ("rust", "5.0"), "operatie_5_0": ("operatie", "5.0")}
METH = {"lucht_cfu_m3": "lucht", "bezinkplaat_cfu_4u": "bezinkplaat",
        "contactplaat_cfu_plaat": "contactplaat", "handschoen_cfu_handschoen": "handschoen"}
zonder_param = lambda i: not any(k in i for k in ("alertniveau", "strengere_actielimiet", "bedrijfslimiet"))

for tabel, beslissing, veld, sleutel in [
    ("tabel_1", "classificatie", "concentratie", lambda i: zonder_param(i) and (i["graad"], i["toestand"], i["grootte"])),
    ("tabel_5", "monitoring_deeltjes", "concentratie", lambda i: zonder_param(i) and (i["graad"], i["toestand"], i["grootte"])),
    ("tabel_2", "kwalificatie", "cfu", lambda i: (i["graad"], i["methode"])),
    ("tabel_6", "monitoring_viabel", "cfu", lambda i: zonder_param(i) and (i["graad"], i["methode"])),
]:
    gezien = waarden(beslissing, sleutel, veld)
    for g, rij in T[tabel]["waarden"].items():
        for kol, lim in rij.items():
            if lim is None:
                continue
            k = (g, *DEELTJES[kol]) if kol in DEELTJES else (g, METH[kol])
            nodig = {lim, lim + 1} | ({lim - 1} if lim > 0 else set())
            mist = nodig - gezien.get(k, set())
            if mist:
                fouten.append(f"{tabel} {k}: geen case voor {sorted(mist)}")

print(f"{len(C)} cases, per eis: {dict(n)}")
if fouten:
    print(f"FAIL — {len(fouten)} fout(en):")
    for f in fouten:
        print("  -", f)
    sys.exit(1)
print("PASS")
