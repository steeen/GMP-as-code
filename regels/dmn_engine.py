"""Uitvoering van de DMN-beslisregels voor EU GMP Annex 1 (tak 1) met pyDMNrules.

Interface:  evalueer(beslissing: str, invoer: dict) -> dict

Alle limietwaarden en alle beslislogica die naar een uitkomst leidt, staan in de
.dmn-bestanden in deze map. Deze module doet uitsluitend:
  1. invoer valideren volgens de invoerdomeinen van register/annex1.yaml
     (-> {"uitkomst": "ongeldige_invoer"});
  2. bij requalificatie: datum_laatste + N kalendermaanden berekenen, met N uit DMN;
  3. bij reeks_grade_a: de maximale telling en de langste reeks opeenvolgende
     tellingen > 0 berekenen;
  4. de juiste beslistabellen in de juiste volgorde aanroepen en de DMN-uitvoer
     teruggeven.
"""
from __future__ import annotations

import calendar
import datetime as dt
import math
import re
from functools import lru_cache
from pathlib import Path

import pyDMNrules

HIER = Path(__file__).resolve().parent

# beslissing -> (DMN-bestand, beslistabellen in uitvoeringsvolgorde).
# De volgorde volgt de informationRequirements (DRD) in elk bestand.
KETENS = {
    "classificatie": ("a1_cls_01_classificatie.dmn", ["Tabel 1 - classificatielimiet", "Classificatie (A1-CLS-01)"]),
    "kwalificatie": ("a1_qual_01_kwalificatie.dmn", ["Tabel 2 - kwalificatielimiet", "Kwalificatie (A1-QUAL-01)"]),
    "requalificatie_interval": ("a1_req_01_requalificatie.dmn", ["Maximaal requalificatie-interval"]),
    "requalificatie_status": ("a1_req_01_requalificatie.dmn", ["Requalificatiestatus (A1-REQ-01)"]),
    "clean_up": ("a1_cu_01_clean_up.dmn", ["Richtwaarde clean-up", "Clean-up (A1-CU-01)"]),
    "monitoring_deeltjes": ("a1_em_01_04_deeltjes.dmn", [
        "Tabel 5 - monitoringlimiet", "Effectieve actielimiet deeltjes (A1-EM-01)",
        "Monitoring totale deeltjes (A1-EM-01)"]),
    "reeks_grade_a": ("a1_em_01_04_deeltjes.dmn", [
        "Reeks-parameters (A1-EM-04)", "Tabel 5 - monitoringlimiet", "Reeks lage tellingen grade A (A1-EM-04)"]),
    "monitoring_viabel": ("a1_em_02_viabel.dmn", [
        "Tabel 6 - actielimiet viabel", "Effectieve actielimiet viabel (A1-EM-02)", "Monitoring viabel (A1-EM-02)"]),
    "opvolging": ("a1_em_03_opvolging.dmn", ["Opvolging (A1-EM-03)"]),
}

# Invoerdomeinen uit register/annex1.yaml (conventies en 'invoer' per eis).
GRADEN = {"A", "B", "C", "D"}
TOESTANDEN = {"rust", "operatie"}
GROOTTES = {"0.5", "5.0"}
METHODEN_KWALIFICATIE = {"lucht", "bezinkplaat", "contactplaat"}
METHODEN_VIABEL = {"lucht", "bezinkplaat", "contactplaat", "handschoen"}

ONGELDIG = {"uitkomst": "ongeldige_invoer"}


class _Ongeldig(Exception):
    """Intern signaal: invoer voldoet niet aan het register."""


class DMNFout(RuntimeError):
    """De DMN-engine gaf een fout of geen uitkomst bij geldige invoer (programmeerfout, geen invoerfout)."""


# ---------------------------------------------------------------- engine
@lru_cache(maxsize=None)
def _model(bestand: str) -> pyDMNrules.DMN:
    dmn = pyDMNrules.DMN()
    status = dmn.useXML((HIER / bestand).read_text(encoding="utf-8"))
    if status.get("errors"):
        raise DMNFout(f"{bestand}: {status['errors']}")
    return dmn


def _beslis(keten: str, data: dict) -> dict:
    bestand, tabellen = KETENS[keten]
    status, resultaat = _model(bestand).decideTables(data, tabellen)
    if status.get("errors"):
        raise DMNFout(f"{keten}: {status['errors']}")
    laatste = resultaat[-1] if isinstance(resultaat, list) else resultaat
    if not isinstance(laatste, dict) or "Result" not in laatste:
        raise DMNFout(f"{keten}: onverwachte uitvoer {resultaat!r}")
    return laatste["Result"]


# ---------------------------------------------------------------- validatie
def _verplicht(invoer: dict, veld: str):
    if veld not in invoer or invoer[veld] is None:
        raise _Ongeldig(veld)
    return invoer[veld]


def _keuze(invoer: dict, veld: str, domein: set) -> str:
    waarde = _verplicht(invoer, veld)
    if not isinstance(waarde, str) or waarde not in domein:
        raise _Ongeldig(veld)
    return waarde


def _is_geheel(waarde) -> bool:
    return isinstance(waarde, int) and not isinstance(waarde, bool)


def _geheel(invoer: dict, veld: str, minimum: int, optioneel: bool = False):
    waarde = invoer.get(veld)
    if waarde is None:
        if optioneel:
            return None
        raise _Ongeldig(veld)
    if not _is_geheel(waarde) or waarde < minimum:
        raise _Ongeldig(veld)
    return waarde


def _getal(invoer: dict, veld: str, minimum: float):
    waarde = _verplicht(invoer, veld)
    if isinstance(waarde, bool) or not isinstance(waarde, (int, float)):
        raise _Ongeldig(veld)
    if isinstance(waarde, float) and not math.isfinite(waarde):
        raise _Ongeldig(veld)
    if waarde < minimum:
        raise _Ongeldig(veld)
    return waarde


_ISO_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _datum(invoer: dict, veld: str) -> dt.date:
    waarde = _verplicht(invoer, veld)
    if isinstance(waarde, dt.datetime):
        raise _Ongeldig(veld)
    if isinstance(waarde, dt.date):
        return waarde
    if not isinstance(waarde, str) or not _ISO_DATUM.match(waarde):
        raise _Ongeldig(veld)
    try:
        return dt.date.fromisoformat(waarde)
    except ValueError:
        raise _Ongeldig(veld) from None


# ---------------------------------------------------------------- rekenhulp
def plus_kalendermaanden(datum: dt.date, maanden: int) -> dt.date:
    """datum + N kalendermaanden; bestaat de dag niet, dan de laatste dag van de doelmaand."""
    totaal = datum.month - 1 + maanden
    jaar, maand = datum.year + totaal // 12, totaal % 12 + 1
    dag = min(datum.day, calendar.monthrange(jaar, maand)[1])
    return dt.date(jaar, maand, dag)


def langste_reeks_boven_nul(tellingen: list[int]) -> int:
    langste = huidig = 0
    for t in tellingen:
        huidig = huidig + 1 if t > 0 else 0
        langste = max(langste, huidig)
    return langste


# ---------------------------------------------------------------- beslissingen
def _classificatie(inv: dict) -> dict:
    data = {
        "graad": _keuze(inv, "graad", GRADEN),
        "toestand": _keuze(inv, "toestand", TOESTANDEN),
        "grootte": _keuze(inv, "grootte", GROOTTES),
        "concentratie": _geheel(inv, "concentratie", 0),
        "bedrijfslimiet": _geheel(inv, "bedrijfslimiet", 1, optioneel=True),  # register: > 0
    }
    return {"uitkomst": _beslis("classificatie", data)["uitkomst"]}


def _kwalificatie(inv: dict) -> dict:
    data = {
        "graad": _keuze(inv, "graad", GRADEN),
        "methode": _keuze(inv, "methode", METHODEN_KWALIFICATIE),
        "cfu": _geheel(inv, "cfu", 0),
    }
    return {"uitkomst": _beslis("kwalificatie", data)["uitkomst"]}


def _requalificatie(inv: dict) -> dict:
    graad = _keuze(inv, "graad", GRADEN)
    laatste = _datum(inv, "datum_laatste")
    evaluatie = _datum(inv, "datum_evaluatie")
    maanden = _beslis("requalificatie_interval", {"graad": graad})["max_interval_maanden"]
    if maanden is None or float(maanden) != int(maanden):
        raise DMNFout(f"requalificatie: ongeldig interval {maanden!r} uit DMN")
    try:
        vervaldatum = plus_kalendermaanden(laatste, int(maanden))
    except (ValueError, OverflowError):  # buiten het datumbereik (jaar > 9999)
        raise _Ongeldig("datum_laatste") from None
    uit = _beslis("requalificatie_status", {
        "datum_laatste": laatste, "datum_evaluatie": evaluatie, "berekende_vervaldatum": vervaldatum})
    vd = uit["vervaldatum"]
    return {"uitkomst": uit["uitkomst"], "vervaldatum": vd.isoformat() if vd is not None else None}


def _clean_up(inv: dict) -> dict:
    return {"uitkomst": _beslis("clean_up", {"minuten": _getal(inv, "minuten", 0)})["uitkomst"]}


def _monitoring_deeltjes(inv: dict) -> dict:
    data = {
        "graad": _keuze(inv, "graad", GRADEN),
        "toestand": _keuze(inv, "toestand", TOESTANDEN),
        "grootte": _keuze(inv, "grootte", GROOTTES),
        "concentratie": _geheel(inv, "concentratie", 0),
        "strengere_actielimiet": _geheel(inv, "strengere_actielimiet", 0, optioneel=True),
        "alertniveau": _geheel(inv, "alertniveau", 0, optioneel=True),
    }
    return {"uitkomst": _beslis("monitoring_deeltjes", data)["uitkomst"]}


def _monitoring_viabel(inv: dict) -> dict:
    data = {
        "graad": _keuze(inv, "graad", GRADEN),
        "methode": _keuze(inv, "methode", METHODEN_VIABEL),
        "cfu": _geheel(inv, "cfu", 0),
        "strengere_actielimiet": _geheel(inv, "strengere_actielimiet", 0, optioneel=True),
        "alertniveau": _geheel(inv, "alertniveau", 0, optioneel=True),
    }
    return {"uitkomst": _beslis("monitoring_viabel", data)["uitkomst"]}


_UITKOMST_NAAM = re.compile(r"^[a-z_]+$")


def _opvolging(inv: dict) -> dict:
    waarde = _verplicht(inv, "uitkomst")
    # Alleen namen uit kleine letters en '_' kunnen een bekende uitkomst zijn; andere tekens
    # (bv. aanhalingstekens) zouden de FEEL-parser van pyDMNrules laten crashen.
    if not isinstance(waarde, str) or not _UITKOMST_NAAM.match(waarde):
        raise _Ongeldig("uitkomst")
    uit = _beslis("opvolging", {"uitkomst": waarde})
    if uit["resultaat"] != "acties":
        return {"uitkomst": uit["resultaat"]}
    return {"acties": list(uit["acties"])}


def _reeks_grade_a(inv: dict) -> dict:
    tellingen = _verplicht(inv, "tellingen")
    if not isinstance(tellingen, (list, tuple)) or len(tellingen) == 0:
        raise _Ongeldig("tellingen")
    if not all(_is_geheel(t) and t >= 0 for t in tellingen):
        raise _Ongeldig("tellingen")
    drempel = _geheel(inv, "drempel_opeenvolgend", 2, optioneel=True)  # register: >= 2
    data = {
        "max_telling": max(tellingen),
        "langste_reeks_boven_nul": langste_reeks_boven_nul(list(tellingen)),
        "drempel_opeenvolgend": drempel,
    }
    return {"uitkomst": _beslis("reeks_grade_a", data)["uitkomst"]}


_BESLISSINGEN = {
    "classificatie": _classificatie,
    "kwalificatie": _kwalificatie,
    "requalificatie": _requalificatie,
    "clean_up": _clean_up,
    "monitoring_deeltjes": _monitoring_deeltjes,
    "monitoring_viabel": _monitoring_viabel,
    "opvolging": _opvolging,
    "reeks_grade_a": _reeks_grade_a,
}


def evalueer(beslissing: str, invoer: dict) -> dict:
    """Evalueer een beslissing uit register/annex1.yaml met de DMN-regels.

    Ongeldige invoer geeft {"uitkomst": "ongeldige_invoer"} (bij requalificatie met
    "vervaldatum": None) en nooit een exceptie. Een onbekende beslissing geeft ValueError.
    """
    if beslissing not in _BESLISSINGEN:
        raise ValueError(f"onbekende beslissing: {beslissing!r}")
    try:
        if not isinstance(invoer, dict):
            raise _Ongeldig("invoer")
        return _BESLISSINGEN[beslissing](invoer)
    except _Ongeldig:
        if beslissing == "requalificatie":
            return {"uitkomst": "ongeldige_invoer", "vervaldatum": None}
        return dict(ONGELDIG)
