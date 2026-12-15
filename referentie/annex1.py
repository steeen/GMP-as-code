"""Onafhankelijke referentie-implementatie van EU GMP Annex 1 (2022), tak 1.

Enige specificatie: register/annex1.yaml (regels) en bron/tabellen.yaml (limieten).
Limietwaarden worden bij het laden uit bron/tabellen.yaml gelezen; er staan geen
limietwaarden in deze code.

Interface: evalueer(beslissing, invoer) -> dict. Gooit nooit een exceptie bij
ongeldige invoer, maar geeft {"uitkomst": "ongeldige_invoer"}.
"""

from __future__ import annotations

import calendar
import math
import re
from datetime import date
from pathlib import Path

import yaml

_HIER = Path(__file__).resolve().parent
_TABELLEN_PAD = _HIER.parent / "bron" / "tabellen.yaml"

GRADEN = ("A", "B", "C", "D")
TOESTANDEN = ("rust", "operatie")
GROOTTES = {"0.5": "0_5", "5.0": "5_0"}
# Methode -> kolomnaam in tabel_2 / tabel_6
METHODE_KOLOM = {
    "lucht": "lucht_cfu_m3",
    "bezinkplaat": "bezinkplaat_cfu_4u",
    "contactplaat": "contactplaat_cfu_plaat",
    "handschoen": "handschoen_cfu_handschoen",
}

ONGELDIG = "ongeldige_invoer"


class _Ongeldig(Exception):
    """Interne markering voor ongeldige invoer; verlaat de module nooit."""


def _laad_tabellen(pad: Path = _TABELLEN_PAD) -> dict:
    with open(pad, encoding="utf-8") as f:
        return yaml.safe_load(f)


TABELLEN = _laad_tabellen()


# --------------------------------------------------------------------------
# Hulpfuncties voor validatie en opzoeken
# --------------------------------------------------------------------------

def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _verplicht(invoer: dict, veld: str):
    if veld not in invoer or invoer[veld] is None:
        raise _Ongeldig(f"verplicht veld ontbreekt: {veld}")
    return invoer[veld]


def _optioneel(invoer: dict, veld: str):
    return invoer.get(veld)


def _int_min(waarde, minimum: int, veld: str) -> int:
    if not _is_int(waarde) or waarde < minimum:
        raise _Ongeldig(f"{veld} moet een geheel getal >= {minimum} zijn")
    return waarde


def _keuze(waarde, toegestaan, veld: str) -> str:
    if not isinstance(waarde, str) or waarde not in toegestaan:
        raise _Ongeldig(f"onbekende waarde voor {veld}: {waarde!r}")
    return waarde


_ISO_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _datum(waarde, veld: str) -> date:
    if not isinstance(waarde, str) or not _ISO_DATUM.match(waarde):
        raise _Ongeldig(f"{veld} is geen ISO-datum JJJJ-MM-DD")
    try:
        return date.fromisoformat(waarde)
    except ValueError as e:
        raise _Ongeldig(f"{veld} is geen geldige datum") from e


def _cel(tabel: str, rij: str, kolom: str):
    """Geeft (waarde, toelichting) voor een cel; waarde None = lege cel."""
    t = TABELLEN[tabel]
    waarde = t["waarden"][rij][kolom]
    toelichting = (t.get("toelichting") or {}).get(f"{rij}.{kolom}", "")
    return waarde, toelichting


def _soort_lege_cel(toelichting: str) -> str:
    """Bepaal het soort lege cel uit de tekst van de toelichting.

    De letter van de voetnoot verschilt per tabel (tabel_1: (b), tabel_5: (a)
    voor 'not predetermined'), dus er wordt op de tekst gelet, niet op de letter.
    """
    t = toelichting.lower()
    if "not predetermined" in t:
        return "not_predetermined"
    if "not specified" in t:
        return "not_specified"
    return "leeg"


def _vergelijk(meting: int, limiet: int) -> bool:
    """True als conform: gelijk aan de limiet is conform (conventies.vergelijking)."""
    return meting <= limiet


# --------------------------------------------------------------------------
# Beslissingen
# --------------------------------------------------------------------------

def classificatie(invoer: dict) -> dict:
    """A1-CLS-01: classificatie op totale deeltjes volgens Tabel 1 (4.27)."""
    graad = _keuze(_verplicht(invoer, "graad"), GRADEN, "graad")
    toestand = _keuze(_verplicht(invoer, "toestand"), TOESTANDEN, "toestand")
    grootte = _keuze(_verplicht(invoer, "grootte"), GROOTTES, "grootte")
    concentratie = _int_min(_verplicht(invoer, "concentratie"), 0, "concentratie")
    bedrijfslimiet = _optioneel(invoer, "bedrijfslimiet")
    if bedrijfslimiet is not None:
        _int_min(bedrijfslimiet, 1, "bedrijfslimiet")

    limiet, toelichting = _cel("tabel_1", graad, f"{toestand}_{GROOTTES[grootte]}")
    if limiet is not None:
        # Stap 3: bedrijfslimiet wordt genegeerd.
        return {"uitkomst": "conform" if _vergelijk(concentratie, limiet) else "niet_conform"}
    soort = _soort_lege_cel(toelichting)
    if soort == "not_specified":
        return {"uitkomst": "geen_limiet_ccs"}
    if soort == "not_predetermined":
        if bedrijfslimiet is None:
            return {"uitkomst": "limiet_niet_vastgelegd"}
        return {"uitkomst": "conform" if _vergelijk(concentratie, bedrijfslimiet) else "niet_conform"}
    raise _Ongeldig("onverwachte lege cel in tabel_1")  # pragma: no cover


def kwalificatie(invoer: dict) -> dict:
    """A1-QUAL-01: microbiële limieten tijdens kwalificatie volgens Tabel 2 (4.31)."""
    graad = _keuze(_verplicht(invoer, "graad"), GRADEN, "graad")
    methode = _keuze(_verplicht(invoer, "methode"),
                     ("lucht", "bezinkplaat", "contactplaat"), "methode")
    cfu = _int_min(_verplicht(invoer, "cfu"), 0, "cfu")
    limiet, _ = _cel("tabel_2", graad, METHODE_KOLOM[methode])
    if limiet is None:
        raise _Ongeldig("lege cel in tabel_2")  # pragma: no cover
    return {"uitkomst": "conform" if _vergelijk(cfu, limiet) else "niet_conform"}


def _plus_maanden(d: date, n: int) -> date:
    """Kalendermaanden optellen; bestaat de dag niet, dan de laatste dag van de maand."""
    m = d.month - 1 + n
    jaar, maand = d.year + m // 12, m % 12 + 1
    dag = min(d.day, calendar.monthrange(jaar, maand)[1])
    return date(jaar, maand, dag)


def requalificatie(invoer: dict) -> dict:
    """A1-REQ-01: maximaal requalificatie-interval (4.32)."""
    graad = _keuze(_verplicht(invoer, "graad"), GRADEN, "graad")
    laatste = _datum(_verplicht(invoer, "datum_laatste"), "datum_laatste")
    evaluatie = _datum(_verplicht(invoer, "datum_evaluatie"), "datum_evaluatie")
    if evaluatie < laatste:
        raise _Ongeldig("datum_evaluatie ligt voor datum_laatste")
    n = TABELLEN["termijnen"]["requalificatie"]["max_interval_maanden"][graad]
    try:
        verval = _plus_maanden(laatste, n)
    except (ValueError, OverflowError) as e:  # buiten het datumbereik
        raise _Ongeldig("vervaldatum buiten bereik") from e
    return {
        "uitkomst": "geldig" if evaluatie <= verval else "verlopen",
        "vervaldatum": verval.isoformat(),
    }


def clean_up(invoer: dict) -> dict:
    """A1-CU-01: clean-up naar rustlimieten, richtwaarde < 20 minuten (4.29)."""
    minuten = _verplicht(invoer, "minuten")
    if isinstance(minuten, bool) or not isinstance(minuten, (int, float)):
        raise _Ongeldig("minuten moet een getal zijn")
    if isinstance(minuten, float) and not math.isfinite(minuten):
        raise _Ongeldig("minuten moet eindig zijn")
    if minuten < 0:
        raise _Ongeldig("minuten moet >= 0 zijn")
    richtwaarde = TABELLEN["termijnen"]["clean_up"]["richtwaarde_minuten"]
    return {"uitkomst": "binnen_richtwaarde" if minuten < richtwaarde else "boven_richtwaarde"}


def _monitoring_uitkomst(meting: int, actielimiet: int, alert) -> dict:
    """Gemeenschappelijke slotstappen van A1-EM-01 (stap 4-7) en A1-EM-02 (stap 6-7)."""
    if alert is not None and alert > actielimiet:
        raise _Ongeldig("alertniveau hoger dan actielimiet")
    if meting > actielimiet:
        return {"uitkomst": "actie_excursie"}
    if alert is not None and meting > alert:
        return {"uitkomst": "alert_excursie"}
    return {"uitkomst": "binnen_limieten"}


def monitoring_deeltjes(invoer: dict) -> dict:
    """A1-EM-01: monitoring totale deeltjes, actielimiet Tabel 5 en alertniveau (9.15, 9.9, 9.10)."""
    graad = _keuze(_verplicht(invoer, "graad"), GRADEN, "graad")
    toestand = _keuze(_verplicht(invoer, "toestand"), TOESTANDEN, "toestand")
    grootte = _keuze(_verplicht(invoer, "grootte"), GROOTTES, "grootte")
    concentratie = _int_min(_verplicht(invoer, "concentratie"), 0, "concentratie")
    s = _optioneel(invoer, "strengere_actielimiet")
    if s is not None:
        _int_min(s, 0, "strengere_actielimiet")
    alert = _optioneel(invoer, "alertniveau")
    if alert is not None:
        _int_min(alert, 0, "alertniveau")

    t, toelichting = _cel("tabel_5", graad, f"{toestand}_{GROOTTES[grootte]}")
    if t is not None:
        if s is None:
            limiet = t
        elif s > t:
            raise _Ongeldig("strengere_actielimiet is ruimer dan de tabel")
        else:
            limiet = s
    else:
        if _soort_lege_cel(toelichting) != "not_predetermined":
            raise _Ongeldig("onverwachte lege cel in tabel_5")  # pragma: no cover
        if s is None:
            return {"uitkomst": "limiet_niet_vastgelegd"}
        limiet = s
    return _monitoring_uitkomst(concentratie, limiet, alert)


def monitoring_viabel(invoer: dict) -> dict:
    """A1-EM-02: monitoring viabele contaminatie, actielimiet Tabel 6 en alertniveau (9.30, 9.9, 9.10)."""
    graad = _keuze(_verplicht(invoer, "graad"), GRADEN, "graad")
    methode = _keuze(_verplicht(invoer, "methode"), METHODE_KOLOM, "methode")
    cfu = _int_min(_verplicht(invoer, "cfu"), 0, "cfu")
    s = _optioneel(invoer, "strengere_actielimiet")
    if s is not None:
        _int_min(s, 0, "strengere_actielimiet")
    alert = _optioneel(invoer, "alertniveau")
    if alert is not None:
        _int_min(alert, 0, "alertniveau")

    t, _ = _cel("tabel_6", graad, METHODE_KOLOM[methode])
    if t is None:
        return {"uitkomst": "geen_limiet"}
    if graad == "A" and (s is not None or alert is not None):
        raise _Ongeldig("alertniveau of strengere actielimiet in grade A")
    if s is not None and s > t:
        raise _Ongeldig("strengere_actielimiet is ruimer dan de tabel")
    limiet = t if s is None else s
    return _monitoring_uitkomst(cfu, limiet, alert)


# Vaste volgorde van acties per uitkomst, uit A1-EM-03.
_OPVOLGING = {
    "actie_excursie": ["root_cause_onderzoek", "impactbeoordeling_batches", "capa"],
    "onderzoeken": ["root_cause_onderzoek"],
    "alert_excursie": ["beoordeling_en_opvolging"],
    "limiet_niet_vastgelegd": ["limiet_vastleggen_risicobeoordeling"],
    "binnen_limieten": [],
    "geen_signaal": [],
    "geen_limiet": [],
}


def opvolging(invoer: dict) -> dict:
    """A1-EM-03: vereiste acties na een monitoringresultaat (9.13)."""
    uitkomst = _verplicht(invoer, "uitkomst")
    if not isinstance(uitkomst, str) or uitkomst not in _OPVOLGING:
        raise _Ongeldig("onbekende uitkomst")
    return {"acties": list(_OPVOLGING[uitkomst])}


def reeks_grade_a(invoer: dict) -> dict:
    """A1-EM-04: reeks van lage tellingen >= 5 um in grade A (9.15, tabel 5 noot 2)."""
    tellingen = _verplicht(invoer, "tellingen")
    if not isinstance(tellingen, list) or len(tellingen) == 0:
        raise _Ongeldig("tellingen moet een niet-lege lijst zijn")
    for x in tellingen:
        _int_min(x, 0, "telling")
    drempel = _optioneel(invoer, "drempel_opeenvolgend")
    if drempel is not None:
        _int_min(drempel, 2, "drempel_opeenvolgend")

    # Actielimiet grade A, 5 um, in operatie, via tabel_5 (gebruikt_limiet_van A1-EM-01).
    limiet, _ = _cel("tabel_5", "A", "operatie_5_0")
    if any(x > limiet for x in tellingen):
        return {"uitkomst": "actie_excursie"}
    if drempel is None:
        return {"uitkomst": "parameter_ontbreekt"}
    reeks = langste = 0
    for x in tellingen:
        reeks = reeks + 1 if x > 0 else 0
        langste = max(langste, reeks)
    return {"uitkomst": "onderzoeken" if langste >= drempel else "geen_signaal"}


_BESLISSINGEN = {
    "classificatie": classificatie,
    "kwalificatie": kwalificatie,
    "requalificatie": requalificatie,
    "clean_up": clean_up,
    "monitoring_deeltjes": monitoring_deeltjes,
    "monitoring_viabel": monitoring_viabel,
    "opvolging": opvolging,
    "reeks_grade_a": reeks_grade_a,
}


def evalueer(beslissing: str, invoer: dict) -> dict:
    """Evalueer een beslissing uit register/annex1.yaml.

    Geeft altijd een dict terug; ongeldige invoer geeft {"uitkomst": "ongeldige_invoer"}
    (bij requalificatie aangevuld met "vervaldatum": None).
    """
    if beslissing == "requalificatie":
        fout = {"uitkomst": ONGELDIG, "vervaldatum": None}
    else:
        fout = {"uitkomst": ONGELDIG}
    functie = _BESLISSINGEN.get(beslissing) if isinstance(beslissing, str) else None
    if functie is None or not isinstance(invoer, dict):
        return fout
    try:
        return functie(invoer)
    except _Ongeldig:
        return fout
    except Exception:  # vangnet: nooit een exceptie naar buiten
        return fout
