"""Authoring-hulpmiddel: schrijft de DMN 1.3-bestanden in regels/ op basis van
bron/tabellen.yaml (limietwaarden) en de beslistabellen hieronder (afgeleid uit
register/annex1.yaml).

De .dmn-bestanden zijn de uitvoerbare bron van waarheid; dit script draait NIET
mee tijdens de evaluatie. Het bestaat alleen om overtypfouten in de limietwaarden
te vermijden en om een DRD-layout (DMNDI) mee te geven, zodat de bestanden netjes
openen in Camunda Modeler / demo.bpmn.io.

Let op: wie de .dmn-bestanden in de Modeler aanpast, mag dit script daarna niet
opnieuw draaien zonder dezelfde wijziging hier door te voeren.

Gebruik:  python3 regels/genereer_dmn.py
"""
from __future__ import annotations

import itertools
from pathlib import Path
from xml.sax.saxutils import escape

import yaml

HIER = Path(__file__).resolve().parent
TABELLEN = HIER.parent / "bron" / "tabellen.yaml"

NS_DMN = "https://www.omg.org/spec/DMN/20191111/MODEL/"
NS_DMNDI = "https://www.omg.org/spec/DMN/20191111/DMNDI/"
NS_DC = "http://www.omg.org/spec/DMN/20180521/DC/"
NS_DI = "http://www.omg.org/spec/DMN/20180521/DI/"

GRADEN = ["A", "B", "C", "D"]
TOESTANDEN = [("rust", "rust"), ("operatie", "operatie")]
GROOTTES = [("0.5", "0_5"), ("5.0", "5_0")]

ANY = "-"


def q(s: str) -> str:
    """FEEL-stringliteral."""
    return f'"{s}"'


def num(v) -> str:
    return "null" if v is None else str(v)


class Model:
    """Bouwt één DMN-definitions-bestand met decisions, inputData en DMNDI."""

    def __init__(self, ident: str, naam: str, documentatie: str):
        self.ident = ident
        self.naam = naam
        self.doc = documentatie
        self.inputs: list[tuple[str, str, str]] = []  # (id, naam, typeRef)
        self.decisions: list[dict] = []
        self._teller = itertools.count(1)

    def nid(self, prefix: str) -> str:
        return f"{prefix}_{next(self._teller)}"

    def input_data(self, naam: str, type_ref: str) -> None:
        self.inputs.append((f"in_{naam}", naam, type_ref))

    def decision(self, ident, naam, beschrijving, hit_policy, kolommen_in, kolommen_uit,
                 regels, vereist_beslissingen=(), vereist_invoer=()):
        """kolommen_in: [(label, typeRef)], kolommen_uit: [(naam, typeRef|None)],
        regels: [([invoer-entries], [uitvoer-entries], toelichting)]"""
        for in_entries, uit_entries, _ in regels:
            assert len(in_entries) == len(kolommen_in), (naam, in_entries)
            assert len(uit_entries) == len(kolommen_uit), (naam, uit_entries)
        self.decisions.append(dict(
            id=ident, naam=naam, beschrijving=beschrijving, hp=hit_policy,
            kin=kolommen_in, kuit=kolommen_uit, regels=regels,
            req_d=list(vereist_beslissingen), req_i=list(vereist_invoer)))

    # ------------------------------------------------------------------ XML
    def xml(self) -> str:
        o: list[str] = []
        o.append('<?xml version="1.0" encoding="UTF-8"?>')
        o.append(
            f'<definitions xmlns="{NS_DMN}" xmlns:dmndi="{NS_DMNDI}" xmlns:dc="{NS_DC}" '
            f'xmlns:di="{NS_DI}" id="{self.ident}" name="{escape(self.naam)}" '
            f'namespace="https://gmp-als-code/annex1/{self.ident}">')
        o.append(f"  <description>{escape(self.doc)}</description>")
        for d in self.decisions:
            o.append(f'  <decision id="{d["id"]}" name="{escape(d["naam"])}">')
            o.append(f"    <description>{escape(d['beschrijving'])}</description>")
            for r in d["req_d"]:
                o.append(f'    <informationRequirement id="ir_{d["id"]}__{r}">'
                         f'<requiredDecision href="#{r}"/></informationRequirement>')
            for r in d["req_i"]:
                o.append(f'    <informationRequirement id="ir_{d["id"]}__in_{r}">'
                         f'<requiredInput href="#in_{r}"/></informationRequirement>')
            o.append(f'    <decisionTable id="dt_{d["id"]}" hitPolicy="{d["hp"]}">')
            for label, tr in d["kin"]:
                o.append(f'      <input id="{self.nid("inp")}" label="{label}">'
                         f'<inputExpression id="{self.nid("ie")}" typeRef="{tr}">'
                         f"<text>{label}</text></inputExpression></input>")
            for naam, tr in d["kuit"]:
                trs = f' typeRef="{tr}"' if tr else ""
                o.append(f'      <output id="{self.nid("out")}" label="{naam}" name="{naam}"{trs}/>')
            for in_e, uit_e, toel in d["regels"]:
                o.append(f'      <rule id="{self.nid("regel")}">')
                if toel:
                    o.append(f"        <description>{escape(toel)}</description>")
                for e in in_e:
                    o.append(f'        <inputEntry id="{self.nid("ie")}"><text>{escape(e)}</text></inputEntry>')
                for e in uit_e:
                    o.append(f'        <outputEntry id="{self.nid("oe")}"><text>{escape(e)}</text></outputEntry>')
                o.append("      </rule>")
            o.append("    </decisionTable>")
            o.append("  </decision>")
        for iid, naam, tr in self.inputs:
            o.append(f'  <inputData id="{iid}" name="{naam}">'
                     f'<variable id="var_{naam}" name="{naam}" typeRef="{tr}"/></inputData>')
        o.extend(self._dmndi())
        o.append("</definitions>")
        return "\n".join(o) + "\n"

    def _dmndi(self) -> list[str]:
        # Eenvoudige layout: beslissingen in een kolom (eerste onderaan), invoer links.
        pos = {}
        n = len(self.decisions)
        for k, d in enumerate(self.decisions):
            pos[d["id"]] = (420, 80 + (n - 1 - k) * 140, 220, 80)
        for k, (iid, _, _) in enumerate(self.inputs):
            pos[iid] = (40, 60 + k * 70, 170, 45)
        o = ["  <dmndi:DMNDI>", f'    <dmndi:DMNDiagram id="drd_{self.ident}">']
        for ident, (x, y, w, h) in pos.items():
            o.append(f'      <dmndi:DMNShape id="shape_{ident}" dmnElementRef="{ident}">'
                     f'<dc:Bounds height="{h}" width="{w}" x="{x}" y="{y}"/></dmndi:DMNShape>')
        for d in self.decisions:
            dx, dy, dw, dh = pos[d["id"]]
            for r in d["req_d"]:
                sx, sy, sw, sh = pos[r]
                o.append(f'      <dmndi:DMNEdge id="edge_{d["id"]}__{r}" dmnElementRef="ir_{d["id"]}__{r}">'
                         f'<di:waypoint x="{sx + sw // 2}" y="{sy}"/>'
                         f'<di:waypoint x="{dx + dw // 2}" y="{dy + dh}"/></dmndi:DMNEdge>')
            for r in d["req_i"]:
                sx, sy, sw, sh = pos[f"in_{r}"]
                o.append(f'      <dmndi:DMNEdge id="edge_{d["id"]}__in_{r}" dmnElementRef="ir_{d["id"]}__in_{r}">'
                         f'<di:waypoint x="{sx + sw}" y="{sy + sh // 2}"/>'
                         f'<di:waypoint x="{dx}" y="{dy + dh // 2}"/></dmndi:DMNEdge>')
        o += ["    </dmndi:DMNDiagram>", "  </dmndi:DMNDI>"]
        return o


# ====================================================================== tabellen
def laad_tabellen() -> dict:
    with open(TABELLEN, encoding="utf-8") as f:
        return yaml.safe_load(f)


def deeltjes_lookup(m: Model, ident, naam, tabel, tabelnaam, paragraaf, statussen):
    """Opzoektabel (graad, toestand, grootte) -> tabellimiet, celstatus."""
    regels = []
    for g in GRADEN:
        for t, tk in TOESTANDEN:
            for s, sk in GROOTTES:
                sleutel = f"{tk}_{sk}"
                waarde = tabel["waarden"][g][sleutel]
                toel_bron = (tabel.get("toelichting") or {}).get(f"{g}.{sleutel}")
                if waarde is None:
                    status = statussen[toel_bron]
                    toel = f"{tabelnaam} ({paragraaf}): lege cel, '{toel_bron}'"
                else:
                    status = "limiet"
                    toel = f"{tabelnaam} ({paragraaf}): {waarde} deeltjes/m3"
                regels.append(([q(g), q(t), q(s)], [num(waarde), q(status)], toel))
    m.decision(ident, naam,
               f"{tabelnaam} van EU GMP Annex 1 (paragraaf {paragraaf}). Waarden overgenomen uit bron/tabellen.yaml. "
               "celstatus 'limiet' = de cel bevat een getal; anders is de cel leeg en zegt de status waarom.",
               "UNIQUE",
               [("graad", "string"), ("toestand", "string"), ("grootte", "string")],
               [("tabellimiet", "number"), ("celstatus", "string")],
               regels, vereist_invoer=["graad", "toestand", "grootte"])


def viabel_lookup(m: Model, ident, naam, tabel, tabelnaam, paragraaf, methoden):
    regels = []
    for g in GRADEN:
        for methode, sleutel in methoden:
            waarde = tabel["waarden"][g][sleutel]
            if waarde is None:
                toel_bron = tabel["toelichting"][f"{g}.{sleutel}"]
                regels.append(([q(g), q(methode)], ["null", q("geen_limiet_in_tabel")],
                               f"{tabelnaam} ({paragraaf}): lege cel, '{toel_bron}'"))
            else:
                extra = " ('no growth')" if waarde == 0 else ""
                regels.append(([q(g), q(methode)], [num(waarde), q("limiet")],
                               f"{tabelnaam} ({paragraaf}): {waarde} cfu ({sleutel}){extra}"))
    m.decision(ident, naam,
               f"{tabelnaam} van EU GMP Annex 1 (paragraaf {paragraaf}). Waarden overgenomen uit bron/tabellen.yaml. "
               "0 = 'no growth': elke telling >= 1 is een overschrijding.",
               "UNIQUE", [("graad", "string"), ("methode", "string")],
               [("tabellimiet", "number"), ("celstatus", "string")],
               regels, vereist_invoer=["graad", "methode"])


# ====================================================================== modellen
def model_classificatie(tab) -> Model:
    m = Model("a1_cls_01", "A1-CLS-01 Classificatie op totale deeltjes (Tabel 1)",
              "Eis A1-CLS-01 uit register/annex1.yaml. Beslissing 'classificatie'.")
    for n, t in [("graad", "string"), ("toestand", "string"), ("grootte", "string"),
                 ("concentratie", "number"), ("bedrijfslimiet", "number")]:
        m.input_data(n, t)
    deeltjes_lookup(m, "tabel_1", "Tabel 1 - classificatielimiet", tab["tabel_1"], "Tabel 1", "4.27",
                    {"not specified (a)": "not_specified_a", "not predetermined (b)": "not_predetermined_b"})
    m.decision("classificatie", "Classificatie (A1-CLS-01)",
               "Stappen 3-5 van de regel van A1-CLS-01. Hit policy FIRST: de eerste passende regel van boven naar "
               "onder geldt. Gelijk aan de limiet is conform. Invoervalidatie (stap 1) gebeurt vooraf.",
               "FIRST",
               [("celstatus", "string"), ("concentratie", "number"), ("bedrijfslimiet", "number")],
               [("uitkomst", "string")],
               [
                   ([q("limiet"), "<= tabellimiet", ANY], [q("conform")],
                    "Stap 3: getal in de tabel; een bedrijfslimiet wordt genegeerd"),
                   ([q("limiet"), ANY, ANY], [q("niet_conform")], "Stap 3: boven de tabellimiet"),
                   ([q("not_specified_a"), ANY, ANY], [q("geen_limiet_ccs")],
                    "Stap 4: 'not specified (a)' - classificatie op 5 um enkel volgens CCS/trends"),
                   ([q("not_predetermined_b"), ANY, "null"], [q("limiet_niet_vastgelegd")],
                    "Stap 5: 'not predetermined (b)' zonder bedrijfslimiet"),
                   ([q("not_predetermined_b"), "<= bedrijfslimiet", ANY], [q("conform")],
                    "Stap 5: vergelijking met de bedrijfslimiet"),
                   ([q("not_predetermined_b"), ANY, ANY], [q("niet_conform")],
                    "Stap 5: boven de bedrijfslimiet"),
               ],
               vereist_beslissingen=["tabel_1"], vereist_invoer=["concentratie", "bedrijfslimiet"])
    return m


def model_kwalificatie(tab) -> Model:
    m = Model("a1_qual_01", "A1-QUAL-01 Microbiele limieten tijdens kwalificatie (Tabel 2)",
              "Eis A1-QUAL-01 uit register/annex1.yaml. Beslissing 'kwalificatie'.")
    for n, t in [("graad", "string"), ("methode", "string"), ("cfu", "number")]:
        m.input_data(n, t)
    viabel_lookup(m, "tabel_2", "Tabel 2 - kwalificatielimiet", tab["tabel_2"], "Tabel 2", "4.31",
                  [("lucht", "lucht_cfu_m3"), ("bezinkplaat", "bezinkplaat_cfu_4u"),
                   ("contactplaat", "contactplaat_cfu_plaat")])
    m.decision("kwalificatie", "Kwalificatie (A1-QUAL-01)",
               "Stap 2 van A1-QUAL-01: cfu <= limiet -> conform. 'handschoen' staat niet in Tabel 2 en wordt bij de "
               "invoervalidatie (stap 1) als ongeldige_invoer afgewezen.",
               "FIRST", [("cfu", "number")], [("uitkomst", "string")],
               [
                   (["<= tabellimiet"], [q("conform")], "cfu kleiner dan of gelijk aan de limiet"),
                   ([ANY], [q("niet_conform")], "boven de limiet (bij 0 = 'no growth': elke groei)"),
               ],
               vereist_beslissingen=["tabel_2"], vereist_invoer=["cfu"])
    return m


def model_requalificatie(tab) -> Model:
    m = Model("a1_req_01", "A1-REQ-01 Maximaal requalificatie-interval",
              "Eis A1-REQ-01 uit register/annex1.yaml. Beslissing 'requalificatie'. Twee stappen: de engine leest "
              "eerst het interval (maanden) uit de tabel; de Python-lijm telt dat aantal kalendermaanden op bij "
              "datum_laatste (laatste dag van de maand als de dag niet bestaat) en geeft het resultaat als "
              "berekende_vervaldatum aan de statustabel.")
    for n, t in [("graad", "string"), ("datum_laatste", "date"), ("datum_evaluatie", "date"),
                 ("berekende_vervaldatum", "date")]:
        m.input_data(n, t)
    termijn = tab["termijnen"]["requalificatie"]
    m.decision("requalificatie_interval", "Maximaal requalificatie-interval",
               f"Paragraaf {termijn['paragraaf']}: maximaal interval tussen (re)kwalificaties, in kalendermaanden.",
               "UNIQUE", [("graad", "string")], [("max_interval_maanden", "number")],
               [([q(g)], [num(termijn["max_interval_maanden"][g])],
                 f"Grade {g}: {termijn['max_interval_maanden'][g]} maanden") for g in GRADEN],
               vereist_invoer=["graad"])
    m.decision("requalificatie_status", "Requalificatiestatus (A1-REQ-01)",
               "Stappen 1 (datumvolgorde), 3 en 4 van A1-REQ-01. Hit policy FIRST. Op de vervaldatum zelf is de "
               "kwalificatie nog geldig.",
               "FIRST", [("datum_evaluatie", "date")],
               [("uitkomst", "string"), ("vervaldatum", "date")],
               [
                   (["< datum_laatste"], [q("ongeldige_invoer"), "null"],
                    "Stap 1: evaluatiedatum voor de laatste kwalificatie; vervaldatum leeg (stap 4)"),
                   (["<= berekende_vervaldatum"], [q("geldig"), "berekende_vervaldatum"],
                    "Stap 3: op of voor de vervaldatum"),
                   ([ANY], [q("verlopen"), "berekende_vervaldatum"], "Stap 3: na de vervaldatum"),
               ],
               vereist_beslissingen=["requalificatie_interval"],
               vereist_invoer=["datum_laatste", "datum_evaluatie", "berekende_vervaldatum"])
    return m


def model_clean_up(tab) -> Model:
    t = tab["termijnen"]["clean_up"]
    m = Model("a1_cu_01", "A1-CU-01 Clean-up naar rustlimieten",
              "Eis A1-CU-01 uit register/annex1.yaml. Beslissing 'clean_up'. Een richtwaarde is geen harde limiet: "
              "boven_richtwaarde vraagt een verantwoording in de kwalificatie, geen afkeuring.")
    m.input_data("minuten", "number")
    m.decision("clean_up_richtwaarde", "Richtwaarde clean-up",
               f"Paragraaf {t['paragraaf']}: clean-up in minder dan {t['richtwaarde_minuten']} minuten ({t['soort']}).",
               "UNIQUE", [], [("richtwaarde_minuten", "number")],
               [([], [num(t["richtwaarde_minuten"])], "Richtwaarde: 'minder dan' deze waarde")])
    m.decision("clean_up", "Clean-up (A1-CU-01)",
               "minuten < richtwaarde -> binnen_richtwaarde; de richtwaarde zelf is dus al boven_richtwaarde.",
               "FIRST", [("minuten", "number")], [("uitkomst", "string")],
               [
                   (["< richtwaarde_minuten"], [q("binnen_richtwaarde")], "strikt minder dan de richtwaarde"),
                   ([ANY], [q("boven_richtwaarde")], "gelijk aan of boven de richtwaarde"),
               ],
               vereist_beslissingen=["clean_up_richtwaarde"], vereist_invoer=["minuten"])
    return m


def model_deeltjes(tab) -> Model:
    m = Model("a1_em_01_04", "A1-EM-01 en A1-EM-04 Monitoring totale deeltjes (Tabel 5)",
              "Eisen A1-EM-01 (beslissing 'monitoring_deeltjes': Tabel 5 -> Effectieve actielimiet -> Monitoring) en "
              "A1-EM-04 (beslissing 'reeks_grade_a': Reeks-parameters -> Tabel 5 -> Reeks). Beide gebruiken dezelfde "
              "Tabel 5, zodat de actielimiet voor grade A, 5 um maar op een plaats staat.")
    for n, t in [("graad", "string"), ("toestand", "string"), ("grootte", "string"),
                 ("concentratie", "number"), ("strengere_actielimiet", "number"), ("alertniveau", "number"),
                 ("max_telling", "number"), ("langste_reeks_boven_nul", "number"),
                 ("drempel_opeenvolgend", "number")]:
        m.input_data(n, t)
    deeltjes_lookup(m, "tabel_5", "Tabel 5 - monitoringlimiet", tab["tabel_5"], "Tabel 5", "9.15",
                    {"not predetermined (a)": "not_predetermined_a"})
    m.decision("effectieve_actielimiet", "Effectieve actielimiet deeltjes (A1-EM-01)",
               "Stap 3 van A1-EM-01. Een bedrijfseigen actielimiet mag strenger zijn (9.9), niet ruimer. "
               "stap = 'verder' als er een effectieve actielimiet is; anders de uitkomst waarmee gestopt wordt.",
               "FIRST", [("celstatus", "string"), ("strengere_actielimiet", "number")],
               [("actielimiet", "number"), ("stap", "string")],
               [
                   ([q("limiet"), "null"], ["tabellimiet", q("verder")], "T is een getal, geen bedrijfslimiet: L = T"),
                   ([q("limiet"), "> tabellimiet"], ["null", q("ongeldige_invoer")],
                    "Bedrijfslimiet ruimer dan de tabel: niet toegestaan"),
                   ([q("limiet"), ANY], ["strengere_actielimiet", q("verder")], "L = strengere bedrijfslimiet"),
                   ([q("not_predetermined_a"), "null"], ["null", q("limiet_niet_vastgelegd")],
                    "Grade D in operatie zonder bedrijfslimiet: stop"),
                   ([q("not_predetermined_a"), ANY], ["strengere_actielimiet", q("verder")],
                    "Grade D in operatie: L = bedrijfslimiet"),
               ],
               vereist_beslissingen=["tabel_5"], vereist_invoer=["strengere_actielimiet"])
    m.decision("monitoring_deeltjes", "Monitoring totale deeltjes (A1-EM-01)",
               "Stappen 4-7 van A1-EM-01. Hit policy FIRST, in de volgorde van het register.",
               "FIRST", [("stap", "string"), ("alertniveau", "number"), ("concentratie", "number")],
               [("uitkomst", "string")],
               [
                   ([q("ongeldige_invoer"), ANY, ANY], [q("ongeldige_invoer")], "Stap 3: bedrijfslimiet ruimer dan tabel"),
                   ([q("limiet_niet_vastgelegd"), ANY, ANY], [q("limiet_niet_vastgelegd")], "Stap 3: geen limiet"),
                   ([q("verder"), "> actielimiet", ANY], [q("ongeldige_invoer")],
                    "Stap 4: alertniveau boven de actielimiet"),
                   ([q("verder"), ANY, "> actielimiet"], [q("actie_excursie")], "Stap 5: boven de actielimiet"),
                   ([q("verder"), "not(null)", "> alertniveau"], [q("alert_excursie")],
                    "Stap 6: boven het alertniveau"),
                   ([q("verder"), ANY, ANY], [q("binnen_limieten")], "Stap 7"),
               ],
               vereist_beslissingen=["effectieve_actielimiet"], vereist_invoer=["alertniveau", "concentratie"])
    m.decision("reeks_parameters", "Reeks-parameters (A1-EM-04)",
               "A1-EM-04 gebruikt de actielimiet uit Tabel 5 voor grade A, in operatie, >= 5 um.",
               "UNIQUE", [], [("graad", "string"), ("toestand", "string"), ("grootte", "string")],
               [([], [q("A"), q("operatie"), q("5.0")], "Tabel 5, grade A, operatie, 5 um")])
    m.decision("reeks_grade_a", "Reeks lage tellingen grade A (A1-EM-04)",
               "Stappen 2-5 van A1-EM-04. De lijm-code berekent max_telling (hoogste telling) en "
               "langste_reeks_boven_nul (langste reeks opeenvolgende tellingen > 0). 'Regelmatig maar niet "
               "opeenvolgend' blijft een beoordeling door QA (open norm).",
               "FIRST", [("max_telling", "number"), ("drempel_opeenvolgend", "number"),
                         ("langste_reeks_boven_nul", "number")],
               [("uitkomst", "string")],
               [
                   (["> tabellimiet", ANY, ANY], [q("actie_excursie")],
                    "Stap 2: een telling boven de actielimiet (Tabel 5, A, 5 um, operatie)"),
                   ([ANY, "null", ANY], [q("parameter_ontbreekt")], "Stap 3: geen drempel_opeenvolgend"),
                   ([ANY, ANY, ">= drempel_opeenvolgend"], [q("onderzoeken")],
                    "Stap 4: minstens drempel opeenvolgende tellingen > 0"),
                   ([ANY, ANY, ANY], [q("geen_signaal")], "Stap 5"),
               ],
               vereist_beslissingen=["tabel_5", "reeks_parameters"],
               vereist_invoer=["max_telling", "drempel_opeenvolgend", "langste_reeks_boven_nul"])
    return m


def model_viabel(tab) -> Model:
    m = Model("a1_em_02", "A1-EM-02 Monitoring viabele contaminatie (Tabel 6)",
              "Eis A1-EM-02 uit register/annex1.yaml. Beslissing 'monitoring_viabel'.")
    for n, t in [("graad", "string"), ("methode", "string"), ("cfu", "number"),
                 ("strengere_actielimiet", "number"), ("alertniveau", "number")]:
        m.input_data(n, t)
    viabel_lookup(m, "tabel_6", "Tabel 6 - actielimiet viabel", tab["tabel_6"], "Tabel 6", "9.30",
                  [("lucht", "lucht_cfu_m3"), ("bezinkplaat", "bezinkplaat_cfu_4u"),
                   ("contactplaat", "contactplaat_cfu_plaat"), ("handschoen", "handschoen_cfu_handschoen")])
    m.decision("effectieve_actielimiet_viabel", "Effectieve actielimiet viabel (A1-EM-02)",
               "Stappen 3-5 van A1-EM-02. stap = 'verder' als er een effectieve actielimiet is; anders de uitkomst "
               "waarmee gestopt wordt.",
               "FIRST", [("celstatus", "string"), ("graad", "string"), ("strengere_actielimiet", "number"),
                         ("alertniveau", "number")],
               [("actielimiet", "number"), ("stap", "string")],
               [
                   ([q("geen_limiet_in_tabel"), ANY, ANY, ANY], ["null", q("geen_limiet")],
                    "Stap 3: lege cel (handschoen in C of D): stop"),
                   ([q("limiet"), q("A"), "not(null)", ANY], ["null", q("ongeldige_invoer")],
                    "Stap 4: grade A ('no growth') met strengere actielimiet"),
                   ([q("limiet"), q("A"), ANY, "not(null)"], ["null", q("ongeldige_invoer")],
                    "Stap 4: grade A ('no growth') met alertniveau"),
                   ([q("limiet"), ANY, "null", ANY], ["tabellimiet", q("verder")], "Stap 5: L = T"),
                   ([q("limiet"), ANY, "> tabellimiet", ANY], ["null", q("ongeldige_invoer")],
                    "Stap 5: bedrijfslimiet ruimer dan de tabel"),
                   ([q("limiet"), ANY, ANY, ANY], ["strengere_actielimiet", q("verder")], "Stap 5: L = S"),
               ],
               vereist_beslissingen=["tabel_6"], vereist_invoer=["graad", "strengere_actielimiet", "alertniveau"])
    m.decision("monitoring_viabel", "Monitoring viabel (A1-EM-02)",
               "Stappen 6-7 van A1-EM-02. Hit policy FIRST.",
               "FIRST", [("stap", "string"), ("alertniveau", "number"), ("cfu", "number")],
               [("uitkomst", "string")],
               [
                   ([q("geen_limiet"), ANY, ANY], [q("geen_limiet")], "Stap 3"),
                   ([q("ongeldige_invoer"), ANY, ANY], [q("ongeldige_invoer")], "Stap 4 of 5"),
                   ([q("verder"), "> actielimiet", ANY], [q("ongeldige_invoer")],
                    "Stap 6: alertniveau boven de actielimiet"),
                   ([q("verder"), ANY, "> actielimiet"], [q("actie_excursie")], "Stap 7: boven de actielimiet"),
                   ([q("verder"), "not(null)", "> alertniveau"], [q("alert_excursie")],
                    "Stap 7: boven het alertniveau"),
                   ([q("verder"), ANY, ANY], [q("binnen_limieten")], "Stap 7"),
               ],
               vereist_beslissingen=["effectieve_actielimiet_viabel"], vereist_invoer=["alertniveau", "cfu"])
    return m


def model_opvolging() -> Model:
    m = Model("a1_em_03", "A1-EM-03 Opvolging na een monitoringresultaat",
              "Eis A1-EM-03 uit register/annex1.yaml. Beslissing 'opvolging'. De acties staan in de vaste volgorde "
              "van het register.")
    m.input_data("uitkomst", "string")
    lijst = lambda *a: "[" + ", ".join(q(x) for x in a) + "]"  # noqa: E731
    m.decision("opvolging", "Opvolging (A1-EM-03)",
               "Vereiste acties per monitoringuitkomst (9.13, Tabel 6 voetnoot c, Tabel 5 voetnoot a). "
               "Elke andere waarde -> ongeldige_invoer.",
               "FIRST", [("uitkomst", "string")], [("acties", None), ("resultaat", "string")],
               [
                   ([q("actie_excursie")], [lijst("root_cause_onderzoek", "impactbeoordeling_batches", "capa"),
                                            q("acties")], "Actie-excursie"),
                   ([q("onderzoeken")], [lijst("root_cause_onderzoek"), q("acties")], "Reeks lage tellingen"),
                   ([q("alert_excursie")], [lijst("beoordeling_en_opvolging"), q("acties")], "Alert-excursie"),
                   ([q("limiet_niet_vastgelegd")], [lijst("limiet_vastleggen_risicobeoordeling"), q("acties")],
                    "Grade D in operatie zonder limiet"),
                   ([q("binnen_limieten")], ["[]", q("acties")], "Geen actie"),
                   ([q("geen_signaal")], ["[]", q("acties")], "Geen actie"),
                   ([q("geen_limiet")], ["[]", q("acties")], "Geen actie"),
                   ([ANY], ["null", q("ongeldige_invoer")], "Andere waarde"),
               ],
               vereist_invoer=["uitkomst"])
    return m


BESTANDEN = {
    "a1_cls_01_classificatie.dmn": model_classificatie,
    "a1_qual_01_kwalificatie.dmn": model_kwalificatie,
    "a1_req_01_requalificatie.dmn": model_requalificatie,
    "a1_cu_01_clean_up.dmn": model_clean_up,
    "a1_em_01_04_deeltjes.dmn": model_deeltjes,
    "a1_em_02_viabel.dmn": model_viabel,
    "a1_em_03_opvolging.dmn": lambda tab: model_opvolging(),
}


def main() -> None:
    tab = laad_tabellen()
    for naam, maak in BESTANDEN.items():
        (HIER / naam).write_text(maak(tab).xml(), encoding="utf-8")
        print("geschreven:", naam)


if __name__ == "__main__":
    main()
