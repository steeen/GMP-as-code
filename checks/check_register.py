"""Controle N1 + N2: structuur van de tabellen en het eisenregister.

Gebruik: python checks/check_register.py   (vanuit de projectmap)
Exitcode 0 = alle controles geslaagd.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
fouten = []


def fout(msg):
    fouten.append(msg)


tabellen = yaml.safe_load((ROOT / "bron/tabellen.yaml").read_text(encoding="utf-8"))
register = yaml.safe_load((ROOT / "register/annex1.yaml").read_text(encoding="utf-8"))
extract = (ROOT / "bron/annex1_extract.md").read_text(encoding="utf-8")

# --- N1: tabellen volledig en consistent -------------------------------------------
GRADEN = ["A", "B", "C", "D"]
KOLOMMEN = {
    "tabel_1": ["rust_0_5", "operatie_0_5", "rust_5_0", "operatie_5_0"],
    "tabel_5": ["rust_0_5", "operatie_0_5", "rust_5_0", "operatie_5_0"],
    "tabel_2": ["lucht_cfu_m3", "bezinkplaat_cfu_4u", "contactplaat_cfu_plaat"],
    "tabel_6": ["lucht_cfu_m3", "bezinkplaat_cfu_4u", "contactplaat_cfu_plaat", "handschoen_cfu_handschoen"],
}
for t, kols in KOLOMMEN.items():
    w = tabellen[t]["waarden"]
    if sorted(w) != GRADEN:
        fout(f"{t}: graden {sorted(w)} != {GRADEN}")
    for g in GRADEN:
        for k in kols:
            if k not in w[g]:
                fout(f"{t}.{g}: kolom {k} ontbreekt")
                continue
            v = w[g][k]
            if v is None:
                if f"{g}.{k}" not in tabellen[t].get("toelichting", {}):
                    fout(f"{t}.{g}.{k}: lege cel zonder toelichting")
            elif not (isinstance(v, int) and v >= 0):
                fout(f"{t}.{g}.{k}: geen geheel getal >= 0 ({v!r})")
        extra = set(w[g]) - set(kols)
        if extra:
            fout(f"{t}.{g}: onbekende kolommen {extra}")

# Interne consistentie die uit de tekst van Annex 1 volgt:
t1, t5 = tabellen["tabel_1"]["waarden"], tabellen["tabel_5"]["waarden"]
for g in GRADEN:
    for k in ["rust_0_5", "operatie_0_5"]:
        if t1[g][k] != t5[g][k]:
            fout(f"0,5 um-limiet van {g}.{k} verschilt tussen tabel 1 en 5")
    for k in ["rust_5_0", "operatie_5_0"]:
        if t1[g][k] is not None and t1[g][k] != t5[g][k]:
            fout(f"5 um-limiet van {g}.{k} verschilt tussen tabel 1 en 5")
for g in ["B", "C", "D"]:
    for k in KOLOMMEN["tabel_2"]:
        if tabellen["tabel_2"]["waarden"][g][k] != tabellen["tabel_6"]["waarden"][g][k]:
            fout(f"tabel 2 en 6 verschillen voor {g}.{k}")

# --- N2: register --------------------------------------------------------------------
VERPLICHT = {"id", "titel", "bron", "type", "uitvoerbaar"}
TYPES = {"numerieke_limiet", "termijn", "richtwaarde", "beslislogica", "procesvereiste",
         "open_norm", "open_norm_geparametriseerd"}
paragrafen_extract = set(re.findall(r"^\| (\d+\.\d+) \|", extract, flags=re.M))

ids = set()
tabel_gebruik = {}
for e in register["eisen"]:
    eid = e.get("id", "?")
    ontbreekt = VERPLICHT - set(e)
    if ontbreekt:
        fout(f"{eid}: velden ontbreken {ontbreekt}")
    if eid in ids:
        fout(f"{eid}: dubbel id")
    ids.add(eid)
    if e.get("type") not in TYPES:
        fout(f"{eid}: onbekend type {e.get('type')}")
    if e.get("uitvoerbaar") and not {"beslissing", "regel", "invoer"} <= set(e):
        fout(f"{eid}: uitvoerbare eis zonder beslissing/regel/invoer")
    if not e.get("uitvoerbaar") and "invulling" not in e:
        fout(f"{eid}: niet-uitvoerbare eis zonder invulling")
    for p in re.findall(r"\b\d+\.\d+\b", str(e.get("bron", {}).get("paragraaf", ""))):
        if p not in paragrafen_extract:
            fout(f"{eid}: paragraaf {p} staat niet in bron/annex1_extract.md")
    tabel = e.get("bron", {}).get("tabel")
    if tabel:
        top = tabel.split(".")[0]
        if top not in tabellen:
            fout(f"{eid}: tabel {tabel} bestaat niet")
        tabel_gebruik.setdefault(tabel, []).append(eid)
    ref = e.get("gebruikt_limiet_van")
    if ref and ref not in {x["id"] for x in register["eisen"]}:
        fout(f"{eid}: verwijst naar onbekende eis {ref}")

for t in ["tabel_1", "tabel_2", "tabel_5", "tabel_6", "termijnen.requalificatie", "termijnen.clean_up"]:
    n = len(tabel_gebruik.get(t, []))
    if n != 1:
        fout(f"{t} wordt door {n} eisen gebruikt (verwacht precies 1): {tabel_gebruik.get(t)}")

print(f"Tabellen: {len(KOLOMMEN)} gecontroleerd. Eisen: {len(ids)}, "
      f"waarvan uitvoerbaar: {sum(1 for e in register['eisen'] if e.get('uitvoerbaar'))}.")
if fouten:
    print(f"FAIL — {len(fouten)} fout(en):")
    for f in fouten:
        print("  -", f)
    sys.exit(1)
print("PASS")
