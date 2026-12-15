"""N3: genereert tests/cases.yaml.

Twee soorten cases:
1. Systematische grenscases per tabelcel (onder / op / boven de limiet), afgeleid uit bron/tabellen.yaml
   met de vergelijkingsconventie van het register (gelijk aan de limiet = conform).
2. Handgeschreven randgevallen per eis (lege cellen, parameters, ongeldige invoer, datums, reeksen).

Gebruik: python tests/genereer_cases.py   (vanuit de projectmap)
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
T = yaml.safe_load((ROOT / "bron/tabellen.yaml").read_text(encoding="utf-8"))

cases = []


def case(eis, beslissing, invoer, verwacht, oms):
    cases.append({
        "id": f"{eis}-{sum(1 for c in cases if c['eis'] == eis) + 1:03d}",
        "eis": eis, "beslissing": beslissing, "omschrijving": oms,
        "invoer": invoer, "verwacht": verwacht,
    })


def grenzen(limiet):
    """Onder, op en boven de limiet. Bij limiet 0 is er geen 'onder'."""
    out = []
    if limiet > 0:
        out.append((limiet - 1, "onder"))
    out += [(limiet, "op"), (limiet + 1, "boven")]
    return out


DEELTJES = [("rust", "0.5", "rust_0_5"), ("operatie", "0.5", "operatie_0_5"),
            ("rust", "5.0", "rust_5_0"), ("operatie", "5.0", "operatie_5_0")]

# --- A1-CLS-01: Tabel 1 ------------------------------------------------------------
for g, w in T["tabel_1"]["waarden"].items():
    for toestand, grootte, kol in DEELTJES:
        lim = w[kol]
        basis = {"graad": g, "toestand": toestand, "grootte": grootte}
        if lim is None:
            continue
        for v, wat in grenzen(lim):
            case("A1-CLS-01", "classificatie", {**basis, "concentratie": v},
                 {"uitkomst": "conform" if v <= lim else "niet_conform"},
                 f"Tabel 1 {g} {toestand} {grootte} um: {wat} limiet {lim}")

for g, toestand in [("A", "rust"), ("A", "operatie"), ("B", "rust")]:
    case("A1-CLS-01", "classificatie",
         {"graad": g, "toestand": toestand, "grootte": "5.0", "concentratie": 10},
         {"uitkomst": "geen_limiet_ccs"}, f"{g} {toestand} 5 um: not specified (a)")
case("A1-CLS-01", "classificatie",
     {"graad": "A", "toestand": "operatie", "grootte": "5.0", "concentratie": 0, "bedrijfslimiet": 20},
     {"uitkomst": "geen_limiet_ccs"}, "Bedrijfslimiet geldt niet voor cellen met voetnoot (a)")
for grootte in ["0.5", "5.0"]:
    case("A1-CLS-01", "classificatie",
         {"graad": "D", "toestand": "operatie", "grootte": grootte, "concentratie": 1000},
         {"uitkomst": "limiet_niet_vastgelegd"}, f"D operatie {grootte} um zonder bedrijfslimiet")
case("A1-CLS-01", "classificatie",
     {"graad": "D", "toestand": "operatie", "grootte": "0.5", "concentratie": 5000000, "bedrijfslimiet": 5000000},
     {"uitkomst": "conform"}, "D operatie: op de bedrijfslimiet")
case("A1-CLS-01", "classificatie",
     {"graad": "D", "toestand": "operatie", "grootte": "0.5", "concentratie": 5000001, "bedrijfslimiet": 5000000},
     {"uitkomst": "niet_conform"}, "D operatie: boven de bedrijfslimiet")
case("A1-CLS-01", "classificatie",
     {"graad": "C", "toestand": "rust", "grootte": "0.5", "concentratie": 352001, "bedrijfslimiet": 9999999},
     {"uitkomst": "niet_conform"}, "Bedrijfslimiet wordt genegeerd bij een cel met getal")
for oms, inv in [
    ("Onbekende graad", {"graad": "E", "toestand": "rust", "grootte": "0.5", "concentratie": 1}),
    ("Onbekende toestand", {"graad": "A", "toestand": "stilstand", "grootte": "0.5", "concentratie": 1}),
    ("Onbekende grootte", {"graad": "A", "toestand": "rust", "grootte": "1.0", "concentratie": 1}),
    ("Negatieve concentratie", {"graad": "A", "toestand": "rust", "grootte": "0.5", "concentratie": -1}),
    ("Bedrijfslimiet 0", {"graad": "D", "toestand": "operatie", "grootte": "0.5", "concentratie": 1, "bedrijfslimiet": 0}),
]:
    case("A1-CLS-01", "classificatie", inv, {"uitkomst": "ongeldige_invoer"}, oms)

# --- A1-QUAL-01: Tabel 2 -----------------------------------------------------------
MQ = [("lucht", "lucht_cfu_m3"), ("bezinkplaat", "bezinkplaat_cfu_4u"), ("contactplaat", "contactplaat_cfu_plaat")]
for g, w in T["tabel_2"]["waarden"].items():
    for m, kol in MQ:
        lim = w[kol]
        for v, wat in grenzen(lim):
            case("A1-QUAL-01", "kwalificatie", {"graad": g, "methode": m, "cfu": v},
                 {"uitkomst": "conform" if v <= lim else "niet_conform"},
                 f"Tabel 2 {g} {m}: {wat} limiet {lim}")
case("A1-QUAL-01", "kwalificatie", {"graad": "B", "methode": "handschoen", "cfu": 0},
     {"uitkomst": "ongeldige_invoer"}, "Handschoen komt niet voor in Tabel 2")
case("A1-QUAL-01", "kwalificatie", {"graad": "B", "methode": "lucht", "cfu": -3},
     {"uitkomst": "ongeldige_invoer"}, "Negatieve telling")

# --- A1-REQ-01: requalificatie -----------------------------------------------------
for g, laatste, evaluatie, verval, uit, oms in [
    ("A", "2026-01-15", "2026-07-15", "2026-07-15", "geldig", "A: precies op de vervaldatum"),
    ("A", "2026-01-15", "2026-07-16", "2026-07-15", "verlopen", "A: één dag na de vervaldatum"),
    ("B", "2026-01-15", "2026-03-01", "2026-07-15", "geldig", "B: ruim binnen 6 maanden"),
    ("C", "2026-01-15", "2027-01-15", "2027-01-15", "geldig", "C: precies 12 maanden"),
    ("D", "2026-01-15", "2027-01-16", "2027-01-15", "verlopen", "D: 12 maanden en één dag"),
    ("C", "2026-01-15", "2026-07-16", "2027-01-15", "geldig", "C: 6 maanden is geen probleem"),
    ("A", "2026-08-31", "2027-02-28", "2027-02-28", "geldig", "Maandeinde: 31 aug + 6 mnd = 28 feb"),
    ("A", "2026-08-31", "2027-03-01", "2027-02-28", "verlopen", "Maandeinde: 1 maart is te laat"),
    ("B", "2027-08-31", "2028-02-29", "2028-02-29", "geldig", "Schrikkeljaar: 31 aug + 6 mnd = 29 feb"),
    ("C", "2028-02-29", "2029-02-28", "2029-02-28", "geldig", "29 feb + 12 mnd = 28 feb"),
    ("A", "2026-03-31", "2026-09-30", "2026-09-30", "geldig", "31 maart + 6 mnd = 30 sept"),
    ("A", "2026-05-10", "2026-05-10", "2026-11-10", "geldig", "Evaluatie op de dag van kwalificatie"),
]:
    case("A1-REQ-01", "requalificatie", {"graad": g, "datum_laatste": laatste, "datum_evaluatie": evaluatie},
         {"uitkomst": uit, "vervaldatum": verval}, oms)
for oms, inv in [
    ("Evaluatie vóór kwalificatie", {"graad": "A", "datum_laatste": "2026-05-10", "datum_evaluatie": "2026-05-09"}),
    ("Ongeldige datum", {"graad": "A", "datum_laatste": "2026-02-30", "datum_evaluatie": "2026-05-09"}),
    ("Onbekende graad", {"graad": "X", "datum_laatste": "2026-01-01", "datum_evaluatie": "2026-02-01"}),
]:
    case("A1-REQ-01", "requalificatie", inv, {"uitkomst": "ongeldige_invoer", "vervaldatum": None}, oms)

# --- A1-CU-01: clean-up ------------------------------------------------------------
for m, uit, oms in [(0, "binnen_richtwaarde", "0 minuten"), (19, "binnen_richtwaarde", "onder 20"),
                    (19.5, "binnen_richtwaarde", "19,5 minuten"), (20, "boven_richtwaarde", "precies 20 is niet 'minder dan 20'"),
                    (21, "boven_richtwaarde", "boven 20"), (-1, "ongeldige_invoer", "negatief")]:
    case("A1-CU-01", "clean_up", {"minuten": m}, {"uitkomst": uit}, oms)

# --- A1-EM-01: monitoring totale deeltjes, Tabel 5 ----------------------------------
for g, w in T["tabel_5"]["waarden"].items():
    for toestand, grootte, kol in DEELTJES:
        lim = w[kol]
        if lim is None:
            continue
        basis = {"graad": g, "toestand": toestand, "grootte": grootte}
        for v, wat in grenzen(lim):
            case("A1-EM-01", "monitoring_deeltjes", {**basis, "concentratie": v},
                 {"uitkomst": "binnen_limieten" if v <= lim else "actie_excursie"},
                 f"Tabel 5 {g} {toestand} {grootte} um: {wat} actielimiet {lim}")

b = {"graad": "B", "toestand": "operatie", "grootte": "0.5"}  # tabellimiet 352000
for inv, uit, oms in [
    ({**b, "concentratie": 100000, "alertniveau": 100000}, "binnen_limieten", "Op het alertniveau"),
    ({**b, "concentratie": 100001, "alertniveau": 100000}, "alert_excursie", "Net boven het alertniveau"),
    ({**b, "concentratie": 352000, "alertniveau": 100000}, "alert_excursie", "Op de actielimiet, boven alert"),
    ({**b, "concentratie": 352001, "alertniveau": 100000}, "actie_excursie", "Boven de actielimiet"),
    ({**b, "concentratie": 200000, "strengere_actielimiet": 150000}, "actie_excursie", "Boven de strengere bedrijfslimiet"),
    ({**b, "concentratie": 150000, "strengere_actielimiet": 150000}, "binnen_limieten", "Op de strengere bedrijfslimiet"),
    ({**b, "concentratie": 120000, "strengere_actielimiet": 150000, "alertniveau": 100000}, "alert_excursie", "Alert onder strengere limiet"),
    ({**b, "concentratie": 1, "strengere_actielimiet": 400000}, "ongeldige_invoer", "Bedrijfslimiet ruimer dan de tabel"),
    ({**b, "concentratie": 1, "alertniveau": 400000}, "ongeldige_invoer", "Alertniveau boven de actielimiet"),
    ({**b, "concentratie": 1, "strengere_actielimiet": 100000, "alertniveau": 120000}, "ongeldige_invoer", "Alert boven de strengere limiet"),
    ({**b, "concentratie": 352000, "alertniveau": 352000}, "binnen_limieten", "Alert gelijk aan actielimiet is toegestaan"),
    ({"graad": "A", "toestand": "operatie", "grootte": "5.0", "concentratie": 29}, "binnen_limieten", "A 5 um op 29"),
    ({"graad": "A", "toestand": "operatie", "grootte": "5.0", "concentratie": 30}, "actie_excursie", "A 5 um op 30"),
    ({"graad": "D", "toestand": "operatie", "grootte": "0.5", "concentratie": 1000}, "limiet_niet_vastgelegd", "D operatie zonder bedrijfslimiet"),
    ({"graad": "D", "toestand": "operatie", "grootte": "0.5", "concentratie": 1000, "alertniveau": 10}, "limiet_niet_vastgelegd", "D operatie: alert alleen zonder actielimiet"),
    ({"graad": "D", "toestand": "operatie", "grootte": "5.0", "concentratie": 40000, "strengere_actielimiet": 40000}, "binnen_limieten", "D operatie: op bedrijfslimiet"),
    ({"graad": "D", "toestand": "operatie", "grootte": "5.0", "concentratie": 40001, "strengere_actielimiet": 40000}, "actie_excursie", "D operatie: boven bedrijfslimiet"),
    ({"graad": "D", "toestand": "operatie", "grootte": "5.0", "concentratie": 35000, "strengere_actielimiet": 40000, "alertniveau": 30000}, "alert_excursie", "D operatie: alert-excursie"),
    ({"graad": "C", "toestand": "rust", "grootte": "0.5", "concentratie": -5}, "ongeldige_invoer", "Negatieve concentratie"),
    ({"graad": "C", "toestand": "rust", "grootte": "0.3", "concentratie": 5}, "ongeldige_invoer", "Onbekende grootte"),
]:
    case("A1-EM-01", "monitoring_deeltjes", inv, {"uitkomst": uit}, oms)

# --- A1-EM-02: monitoring viabel, Tabel 6 -------------------------------------------
MV = [("lucht", "lucht_cfu_m3"), ("bezinkplaat", "bezinkplaat_cfu_4u"),
      ("contactplaat", "contactplaat_cfu_plaat"), ("handschoen", "handschoen_cfu_handschoen")]
for g, w in T["tabel_6"]["waarden"].items():
    for m, kol in MV:
        lim = w[kol]
        if lim is None:
            case("A1-EM-02", "monitoring_viabel", {"graad": g, "methode": m, "cfu": 3},
                 {"uitkomst": "geen_limiet"}, f"Tabel 6 {g} {m}: geen limiet")
            continue
        for v, wat in grenzen(lim):
            case("A1-EM-02", "monitoring_viabel", {"graad": g, "methode": m, "cfu": v},
                 {"uitkomst": "binnen_limieten" if v <= lim else "actie_excursie"},
                 f"Tabel 6 {g} {m}: {wat} actielimiet {lim}")
for inv, uit, oms in [
    ({"graad": "C", "methode": "lucht", "cfu": 50, "alertniveau": 50}, "binnen_limieten", "Op het alertniveau"),
    ({"graad": "C", "methode": "lucht", "cfu": 51, "alertniveau": 50}, "alert_excursie", "Boven alert, onder actie"),
    ({"graad": "C", "methode": "lucht", "cfu": 101, "alertniveau": 50}, "actie_excursie", "Boven actie"),
    ({"graad": "B", "methode": "handschoen", "cfu": 3, "strengere_actielimiet": 2}, "actie_excursie", "Boven strengere limiet"),
    ({"graad": "B", "methode": "handschoen", "cfu": 2, "strengere_actielimiet": 2}, "binnen_limieten", "Op strengere limiet"),
    ({"graad": "B", "methode": "lucht", "cfu": 1, "strengere_actielimiet": 11}, "ongeldige_invoer", "Strengere limiet ruimer dan de tabel"),
    ({"graad": "D", "methode": "contactplaat", "cfu": 1, "alertniveau": 51}, "ongeldige_invoer", "Alert boven de actielimiet"),
    ({"graad": "A", "methode": "lucht", "cfu": 0, "alertniveau": 0}, "ongeldige_invoer", "Grade A: geen alertniveau bij viabel"),
    ({"graad": "A", "methode": "lucht", "cfu": 0, "strengere_actielimiet": 0}, "ongeldige_invoer", "Grade A: geen strengere limiet bij viabel"),
    ({"graad": "C", "methode": "handschoen", "cfu": 3, "alertniveau": 1}, "geen_limiet", "Geen limiet gaat voor parameters"),
    ({"graad": "B", "methode": "neusswab", "cfu": 0}, "ongeldige_invoer", "Onbekende methode"),
    ({"graad": "B", "methode": "lucht", "cfu": -1}, "ongeldige_invoer", "Negatieve telling"),
]:
    case("A1-EM-02", "monitoring_viabel", inv, {"uitkomst": uit}, oms)

# --- A1-EM-03: opvolging -----------------------------------------------------------
for uitkomst, acties in [
    ("actie_excursie", ["root_cause_onderzoek", "impactbeoordeling_batches", "capa"]),
    ("onderzoeken", ["root_cause_onderzoek"]),
    ("alert_excursie", ["beoordeling_en_opvolging"]),
    ("limiet_niet_vastgelegd", ["limiet_vastleggen_risicobeoordeling"]),
    ("binnen_limieten", []), ("geen_signaal", []), ("geen_limiet", []),
]:
    case("A1-EM-03", "opvolging", {"uitkomst": uitkomst}, {"acties": acties}, f"Opvolging na {uitkomst}")
for u in ["conform", "onbekend", ""]:
    case("A1-EM-03", "opvolging", {"uitkomst": u}, {"uitkomst": "ongeldige_invoer"}, f"Onbekende uitkomst '{u}'")

# --- A1-EM-04: reeks lage tellingen >= 5 um in grade A ------------------------------
for tel, drempel, uit, oms in [
    ([0, 0, 0, 0], 3, "geen_signaal", "Geen tellingen"),
    ([0, 1, 0, 2, 0, 1], 3, "geen_signaal", "Verspreide losse tellingen"),
    ([0, 1, 2, 0], 3, "geen_signaal", "Twee opeenvolgend, drempel 3"),
    ([0, 1, 2, 3, 0], 3, "onderzoeken", "Precies drie opeenvolgend"),
    ([5, 5, 5, 5, 5], 3, "onderzoeken", "Vijf opeenvolgend"),
    ([1, 1], 2, "onderzoeken", "Drempel 2"),
    ([29, 0, 0], 3, "geen_signaal", "Telling op de actielimiet"),
    ([30], 3, "actie_excursie", "Telling boven de actielimiet"),
    ([1, 1, 1, 30], 3, "actie_excursie", "Actie-excursie gaat voor onderzoeken"),
    ([30, 0], None, "actie_excursie", "Actie-excursie gaat voor ontbrekende parameter"),
    ([1, 1, 1], None, "parameter_ontbreekt", "Geen drempel opgegeven"),
    ([], 3, "ongeldige_invoer", "Lege lijst"),
    ([1, -1], 3, "ongeldige_invoer", "Negatieve telling"),
    ([1, 1], 1, "ongeldige_invoer", "Drempel kleiner dan 2"),
]:
    inv = {"tellingen": tel}
    if drempel is not None:
        inv["drempel_opeenvolgend"] = drempel
    case("A1-EM-04", "reeks_grade_a", inv, {"uitkomst": uit}, oms)

uit_pad = ROOT / "tests/cases.yaml"
uit_pad.write_text(
    "# Gegenereerd door tests/genereer_cases.py — niet met de hand aanpassen.\n"
    + yaml.safe_dump({"cases": cases}, allow_unicode=True, sort_keys=False, width=120),
    encoding="utf-8",
)
print(f"{len(cases)} cases geschreven naar {uit_pad.relative_to(ROOT)}")
