"""Smoke-tests voor de DMN-implementatie (eigen voorbeelden uit register/annex1.yaml)."""
import xml.etree.ElementTree as et
from pathlib import Path

import pytest
import yaml

from dmn_engine import KETENS, evalueer

HIER = Path(__file__).resolve().parent
NS = {"d": "https://www.omg.org/spec/DMN/20191111/MODEL/"}


@pytest.mark.parametrize("beslissing,invoer,verwacht", [
    # A1-CLS-01
    ("classificatie", dict(graad="A", toestand="rust", grootte="0.5", concentratie=3520), "conform"),
    ("classificatie", dict(graad="A", toestand="rust", grootte="0.5", concentratie=3521), "niet_conform"),
    ("classificatie", dict(graad="B", toestand="rust", grootte="5.0", concentratie=0), "geen_limiet_ccs"),
    ("classificatie", dict(graad="D", toestand="operatie", grootte="0.5", concentratie=10), "limiet_niet_vastgelegd"),
    ("classificatie", dict(graad="D", toestand="operatie", grootte="0.5", concentratie=10, bedrijfslimiet=10), "conform"),
    ("classificatie", dict(graad="C", toestand="rust", grootte="0.5", concentratie=1, bedrijfslimiet=0), "ongeldige_invoer"),
    # A1-QUAL-01
    ("kwalificatie", dict(graad="A", methode="bezinkplaat", cfu=1), "niet_conform"),
    ("kwalificatie", dict(graad="D", methode="lucht", cfu=200), "conform"),
    ("kwalificatie", dict(graad="B", methode="handschoen", cfu=0), "ongeldige_invoer"),
    # A1-CU-01
    ("clean_up", dict(minuten=19), "binnen_richtwaarde"),
    ("clean_up", dict(minuten=20), "boven_richtwaarde"),
    # A1-EM-01
    ("monitoring_deeltjes", dict(graad="B", toestand="operatie", grootte="5.0", concentratie=2930), "binnen_limieten"),
    ("monitoring_deeltjes", dict(graad="B", toestand="operatie", grootte="5.0", concentratie=2931), "actie_excursie"),
    ("monitoring_deeltjes", dict(graad="B", toestand="rust", grootte="5.0", concentratie=20, alertniveau=15), "alert_excursie"),
    ("monitoring_deeltjes", dict(graad="B", toestand="rust", grootte="5.0", concentratie=1, strengere_actielimiet=30), "ongeldige_invoer"),
    ("monitoring_deeltjes", dict(graad="D", toestand="operatie", grootte="0.5", concentratie=1, alertniveau=5), "limiet_niet_vastgelegd"),
    # A1-EM-02
    ("monitoring_viabel", dict(graad="A", methode="handschoen", cfu=1), "actie_excursie"),
    ("monitoring_viabel", dict(graad="A", methode="lucht", cfu=0, alertniveau=0), "ongeldige_invoer"),
    ("monitoring_viabel", dict(graad="D", methode="handschoen", cfu=500, strengere_actielimiet=1), "geen_limiet"),
    ("monitoring_viabel", dict(graad="C", methode="lucht", cfu=60, alertniveau=50), "alert_excursie"),
    # A1-EM-04
    ("reeks_grade_a", dict(tellingen=[0, 2, 3, 0], drempel_opeenvolgend=2), "onderzoeken"),
    ("reeks_grade_a", dict(tellingen=[0, 2, 0, 3], drempel_opeenvolgend=2), "geen_signaal"),
    ("reeks_grade_a", dict(tellingen=[30]), "actie_excursie"),
    ("reeks_grade_a", dict(tellingen=[1, 1]), "parameter_ontbreekt"),
    ("reeks_grade_a", dict(tellingen=[1, 1], drempel_opeenvolgend=1), "ongeldige_invoer"),
])
def test_uitkomst(beslissing, invoer, verwacht):
    assert evalueer(beslissing, invoer) == {"uitkomst": verwacht}


def test_requalificatie_einde_maand():
    assert evalueer("requalificatie", dict(graad="A", datum_laatste="2025-08-31", datum_evaluatie="2026-02-28")) == \
        {"uitkomst": "geldig", "vervaldatum": "2026-02-28"}
    assert evalueer("requalificatie", dict(graad="A", datum_laatste="2025-08-31", datum_evaluatie="2026-03-01")) == \
        {"uitkomst": "verlopen", "vervaldatum": "2026-02-28"}
    assert evalueer("requalificatie", dict(graad="C", datum_laatste="2025-03-10", datum_evaluatie="2025-03-09")) == \
        {"uitkomst": "ongeldige_invoer", "vervaldatum": None}


def test_opvolging():
    assert evalueer("opvolging", {"uitkomst": "actie_excursie"}) == \
        {"acties": ["root_cause_onderzoek", "impactbeoordeling_batches", "capa"]}
    assert evalueer("opvolging", {"uitkomst": "binnen_limieten"}) == {"acties": []}
    assert evalueer("opvolging", {"uitkomst": "conform"}) == {"uitkomst": "ongeldige_invoer"}


def test_ongeldige_invoer_geeft_geen_exceptie():
    for b in ["classificatie", "kwalificatie", "clean_up", "monitoring_deeltjes", "monitoring_viabel",
              "opvolging", "reeks_grade_a"]:
        assert evalueer(b, {}) == {"uitkomst": "ongeldige_invoer"}
        assert evalueer(b, None) == {"uitkomst": "ongeldige_invoer"}
    assert evalueer("requalificatie", {"graad": "A", "datum_laatste": "2025-02-30",
                                       "datum_evaluatie": "2025-03-01"}) == \
        {"uitkomst": "ongeldige_invoer", "vervaldatum": None}


def _lookup(bestand: str, beslissing_id: str) -> dict:
    root = et.parse(HIER / bestand).getroot()
    tabel = root.find(f"d:decision[@id='{beslissing_id}']/d:decisionTable", NS)
    uit = {}
    for regel in tabel.findall("d:rule", NS):
        sleutel = tuple(e.find("d:text", NS).text.strip('"') for e in regel.findall("d:inputEntry", NS))
        waarde = regel.findall("d:outputEntry", NS)[0].find("d:text", NS).text
        uit[sleutel] = None if waarde == "null" else int(waarde)
    return uit


def test_dmn_limieten_gelijk_aan_bron():
    """De limietwaarden in de DMN-opzoektabellen zijn exact die van bron/tabellen.yaml."""
    tab = yaml.safe_load((HIER.parent / "bron" / "tabellen.yaml").read_text(encoding="utf-8"))
    for bestand, ident, sleutel in [("a1_cls_01_classificatie.dmn", "tabel_1", "tabel_1"),
                                    ("a1_em_01_04_deeltjes.dmn", "tabel_5", "tabel_5")]:
        dmn = _lookup(bestand, ident)
        verwacht = {(g, t, s): tab[sleutel]["waarden"][g][f"{t}_{s.replace('.', '_')}"]
                    for g in "ABCD" for t in ("rust", "operatie") for s in ("0.5", "5.0")}
        assert dmn == verwacht
    for bestand, ident, sleutel in [("a1_qual_01_kwalificatie.dmn", "tabel_2", "tabel_2"),
                                    ("a1_em_02_viabel.dmn", "tabel_6", "tabel_6")]:
        dmn = _lookup(bestand, ident)
        verwacht = {(g, k.split("_")[0]): v for g, rij in tab[sleutel]["waarden"].items() for k, v in rij.items()}
        assert dmn == verwacht
    assert _lookup("a1_req_01_requalificatie.dmn", "requalificatie_interval") == \
        {(g,): n for g, n in tab["termijnen"]["requalificatie"]["max_interval_maanden"].items()}


def test_alle_dmn_bestanden_laden():
    import pyDMNrules
    for bestand in sorted({b for b, _ in KETENS.values()}):
        assert pyDMNrules.DMN().useXML((HIER / bestand).read_text(encoding="utf-8")) == {}
