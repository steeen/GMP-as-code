"""Eigen tests voor de referentie-implementatie, opgesteld uit register/annex1.yaml."""

import pytest

from annex1 import evalueer

ONG = {"uitkomst": "ongeldige_invoer"}


def u(beslissing, **invoer):
    return evalueer(beslissing, invoer)["uitkomst"]


# ---------------- A1-CLS-01 ----------------
class TestClassificatie:
    def test_gelijk_aan_limiet_is_conform(self):
        assert u("classificatie", graad="A", toestand="rust", grootte="0.5", concentratie=3520) == "conform"

    def test_boven_limiet(self):
        assert u("classificatie", graad="A", toestand="rust", grootte="0.5", concentratie=3521) == "niet_conform"

    def test_c_operatie_5um(self):
        assert u("classificatie", graad="C", toestand="operatie", grootte="5.0", concentratie=29300) == "conform"
        assert u("classificatie", graad="C", toestand="operatie", grootte="5.0", concentratie=29301) == "niet_conform"

    @pytest.mark.parametrize("graad,toestand", [("A", "rust"), ("A", "operatie"), ("B", "rust")])
    def test_not_specified(self, graad, toestand):
        assert u("classificatie", graad=graad, toestand=toestand, grootte="5.0", concentratie=10**9) == "geen_limiet_ccs"
        assert u("classificatie", graad=graad, toestand=toestand, grootte="5.0", concentratie=5,
                 bedrijfslimiet=1) == "geen_limiet_ccs"

    @pytest.mark.parametrize("grootte", ["0.5", "5.0"])
    def test_not_predetermined(self, grootte):
        basis = dict(graad="D", toestand="operatie", grootte=grootte)
        assert u("classificatie", concentratie=1, **basis) == "limiet_niet_vastgelegd"
        assert u("classificatie", concentratie=1, bedrijfslimiet=None, **basis) == "limiet_niet_vastgelegd"
        assert u("classificatie", concentratie=100, bedrijfslimiet=100, **basis) == "conform"
        assert u("classificatie", concentratie=101, bedrijfslimiet=100, **basis) == "niet_conform"

    def test_bedrijfslimiet_genegeerd_bij_getal(self):
        assert u("classificatie", graad="B", toestand="operatie", grootte="0.5", concentratie=352000,
                 bedrijfslimiet=1) == "conform"

    @pytest.mark.parametrize("invoer", [
        dict(graad="E", toestand="rust", grootte="0.5", concentratie=1),
        dict(graad="a", toestand="rust", grootte="0.5", concentratie=1),
        dict(graad="A", toestand="at rest", grootte="0.5", concentratie=1),
        dict(graad="A", toestand="rust", grootte="0,5", concentratie=1),
        dict(graad="A", toestand="rust", grootte=0.5, concentratie=1),
        dict(graad="A", toestand="rust", grootte="0.5", concentratie=-1),
        dict(graad="A", toestand="rust", grootte="0.5", concentratie=1.5),
        dict(graad="A", toestand="rust", grootte="0.5", concentratie=True),
        dict(graad="A", toestand="rust", grootte="0.5", concentratie="10"),
        dict(graad="A", toestand="rust", grootte="0.5"),
        dict(graad="A", toestand="rust", grootte="0.5", concentratie=None),
        dict(graad="A", toestand="rust", grootte="0.5", concentratie=1, bedrijfslimiet=0),
        dict(graad="D", toestand="operatie", grootte="0.5", concentratie=1, bedrijfslimiet=-5),
        dict(graad="A", toestand="rust", grootte="0.5", concentratie=1, bedrijfslimiet=True),
    ])
    def test_ongeldig(self, invoer):
        assert evalueer("classificatie", invoer) == ONG


# ---------------- A1-QUAL-01 ----------------
class TestKwalificatie:
    def test_no_growth_grade_a(self):
        assert u("kwalificatie", graad="A", methode="lucht", cfu=0) == "conform"
        assert u("kwalificatie", graad="A", methode="contactplaat", cfu=1) == "niet_conform"

    def test_grenzen(self):
        assert u("kwalificatie", graad="C", methode="contactplaat", cfu=25) == "conform"
        assert u("kwalificatie", graad="C", methode="contactplaat", cfu=26) == "niet_conform"
        assert u("kwalificatie", graad="D", methode="bezinkplaat", cfu=100) == "conform"

    @pytest.mark.parametrize("invoer", [
        dict(graad="B", methode="handschoen", cfu=0),
        dict(graad="B", methode="lucht", cfu=-1),
        dict(graad="B", methode="lucht", cfu=False),
        dict(graad="X", methode="lucht", cfu=0),
        dict(graad="B", methode="lucht"),
    ])
    def test_ongeldig(self, invoer):
        assert evalueer("kwalificatie", invoer) == ONG


# ---------------- A1-REQ-01 ----------------
class TestRequalificatie:
    def test_grade_a_zes_maanden(self):
        r = evalueer("requalificatie", dict(graad="A", datum_laatste="2026-01-15", datum_evaluatie="2026-07-15"))
        assert r == {"uitkomst": "geldig", "vervaldatum": "2026-07-15"}
        r = evalueer("requalificatie", dict(graad="A", datum_laatste="2026-01-15", datum_evaluatie="2026-07-16"))
        assert r == {"uitkomst": "verlopen", "vervaldatum": "2026-07-15"}

    def test_grade_c_twaalf_maanden(self):
        r = evalueer("requalificatie", dict(graad="C", datum_laatste="2025-03-01", datum_evaluatie="2026-03-01"))
        assert r == {"uitkomst": "geldig", "vervaldatum": "2026-03-01"}

    def test_eind_van_de_maand(self):
        r = evalueer("requalificatie", dict(graad="B", datum_laatste="2025-08-31", datum_evaluatie="2025-09-01"))
        assert r["vervaldatum"] == "2026-02-28"
        r = evalueer("requalificatie", dict(graad="B", datum_laatste="2027-08-31", datum_evaluatie="2027-09-01"))
        assert r["vervaldatum"] == "2028-02-29"
        r = evalueer("requalificatie", dict(graad="D", datum_laatste="2024-02-29", datum_evaluatie="2024-03-01"))
        assert r["vervaldatum"] == "2025-02-28"

    def test_zelfde_dag(self):
        r = evalueer("requalificatie", dict(graad="A", datum_laatste="2026-01-01", datum_evaluatie="2026-01-01"))
        assert r["uitkomst"] == "geldig"

    @pytest.mark.parametrize("invoer", [
        dict(graad="A", datum_laatste="2026-02-01", datum_evaluatie="2026-01-31"),
        dict(graad="A", datum_laatste="2026-02-30", datum_evaluatie="2026-03-01"),
        dict(graad="A", datum_laatste="01-02-2026", datum_evaluatie="2026-03-01"),
        dict(graad="A", datum_laatste="20260201", datum_evaluatie="2026-03-01"),
        dict(graad="A", datum_laatste="2026-02-01"),
        dict(graad="Z", datum_laatste="2026-02-01", datum_evaluatie="2026-03-01"),
        dict(graad="A", datum_laatste=20260201, datum_evaluatie="2026-03-01"),
    ])
    def test_ongeldig(self, invoer):
        assert evalueer("requalificatie", invoer) == {"uitkomst": "ongeldige_invoer", "vervaldatum": None}


# ---------------- A1-CU-01 ----------------
class TestCleanUp:
    @pytest.mark.parametrize("m,verwacht", [(0, "binnen_richtwaarde"), (19, "binnen_richtwaarde"),
                                            (19.9, "binnen_richtwaarde"), (20, "boven_richtwaarde"),
                                            (45, "boven_richtwaarde")])
    def test_grens(self, m, verwacht):
        assert u("clean_up", minuten=m) == verwacht

    @pytest.mark.parametrize("m", [-1, True, "10", None, float("nan")])
    def test_ongeldig(self, m):
        assert evalueer("clean_up", {"minuten": m}) == ONG


# ---------------- A1-EM-01 ----------------
class TestMonitoringDeeltjes:
    def test_tabellimiet(self):
        b = dict(graad="A", toestand="operatie", grootte="5.0")
        assert u("monitoring_deeltjes", concentratie=29, **b) == "binnen_limieten"
        assert u("monitoring_deeltjes", concentratie=30, **b) == "actie_excursie"

    def test_alert(self):
        b = dict(graad="B", toestand="operatie", grootte="0.5", alertniveau=100000)
        assert u("monitoring_deeltjes", concentratie=100000, **b) == "binnen_limieten"
        assert u("monitoring_deeltjes", concentratie=100001, **b) == "alert_excursie"
        assert u("monitoring_deeltjes", concentratie=352001, **b) == "actie_excursie"

    def test_strengere_limiet(self):
        b = dict(graad="C", toestand="rust", grootte="5.0", strengere_actielimiet=1000)
        assert u("monitoring_deeltjes", concentratie=1000, **b) == "binnen_limieten"
        assert u("monitoring_deeltjes", concentratie=1001, **b) == "actie_excursie"
        assert u("monitoring_deeltjes", concentratie=1, graad="C", toestand="rust", grootte="5.0",
                 strengere_actielimiet=2930) == "binnen_limieten"

    def test_ruimere_limiet_ongeldig(self):
        assert u("monitoring_deeltjes", graad="C", toestand="rust", grootte="5.0", concentratie=1,
                 strengere_actielimiet=2931) == "ongeldige_invoer"

    def test_alert_boven_actie_ongeldig(self):
        assert u("monitoring_deeltjes", graad="A", toestand="rust", grootte="5.0", concentratie=1,
                 alertniveau=30) == "ongeldige_invoer"
        assert u("monitoring_deeltjes", graad="C", toestand="rust", grootte="5.0", concentratie=1,
                 strengere_actielimiet=100, alertniveau=101) == "ongeldige_invoer"
        assert u("monitoring_deeltjes", graad="C", toestand="rust", grootte="5.0", concentratie=1,
                 strengere_actielimiet=100, alertniveau=100) == "binnen_limieten"

    def test_grade_d_operatie(self):
        b = dict(graad="D", toestand="operatie", grootte="0.5")
        assert u("monitoring_deeltjes", concentratie=1, **b) == "limiet_niet_vastgelegd"
        # Stop in stap 3 gaat voor de alertcontrole van stap 4.
        assert u("monitoring_deeltjes", concentratie=1, alertniveau=10**9, **b) == "limiet_niet_vastgelegd"
        assert u("monitoring_deeltjes", concentratie=500, strengere_actielimiet=500, **b) == "binnen_limieten"
        assert u("monitoring_deeltjes", concentratie=501, strengere_actielimiet=500, **b) == "actie_excursie"
        assert u("monitoring_deeltjes", concentratie=401, strengere_actielimiet=500, alertniveau=400,
                 **b) == "alert_excursie"

    def test_actielimiet_nul(self):
        assert u("monitoring_deeltjes", graad="A", toestand="rust", grootte="5.0", concentratie=1,
                 strengere_actielimiet=0) == "actie_excursie"

    @pytest.mark.parametrize("extra", [dict(concentratie=-1), dict(concentratie=1, alertniveau=-1),
                                       dict(concentratie=1, strengere_actielimiet=1.0),
                                       dict(concentratie=1, alertniveau=True)])
    def test_ongeldig(self, extra):
        assert evalueer("monitoring_deeltjes", dict(graad="B", toestand="rust", grootte="0.5", **extra)) == ONG


# ---------------- A1-EM-02 ----------------
class TestMonitoringViabel:
    def test_no_growth(self):
        assert u("monitoring_viabel", graad="A", methode="handschoen", cfu=0) == "binnen_limieten"
        assert u("monitoring_viabel", graad="A", methode="bezinkplaat", cfu=1) == "actie_excursie"

    def test_grade_a_parameters_ongeldig(self):
        assert u("monitoring_viabel", graad="A", methode="lucht", cfu=0, alertniveau=0) == "ongeldige_invoer"
        assert u("monitoring_viabel", graad="A", methode="lucht", cfu=0, strengere_actielimiet=0) == "ongeldige_invoer"

    def test_geen_limiet_handschoen(self):
        assert u("monitoring_viabel", graad="C", methode="handschoen", cfu=999) == "geen_limiet"
        # Stap 3 stopt voor de controle op parameters.
        assert u("monitoring_viabel", graad="D", methode="handschoen", cfu=1, strengere_actielimiet=10**6,
                 alertniveau=10**7) == "geen_limiet"

    def test_alert_en_actie(self):
        b = dict(graad="B", methode="lucht", alertniveau=5)
        assert u("monitoring_viabel", cfu=5, **b) == "binnen_limieten"
        assert u("monitoring_viabel", cfu=6, **b) == "alert_excursie"
        assert u("monitoring_viabel", cfu=10, **b) == "alert_excursie"
        assert u("monitoring_viabel", cfu=11, **b) == "actie_excursie"

    def test_strengere(self):
        assert u("monitoring_viabel", graad="D", methode="contactplaat", cfu=31, strengere_actielimiet=30) == "actie_excursie"
        assert u("monitoring_viabel", graad="D", methode="contactplaat", cfu=1, strengere_actielimiet=51) == "ongeldige_invoer"
        assert u("monitoring_viabel", graad="D", methode="contactplaat", cfu=1, strengere_actielimiet=30,
                 alertniveau=31) == "ongeldige_invoer"

    @pytest.mark.parametrize("invoer", [dict(graad="B", methode="swab", cfu=0), dict(graad="B", methode="lucht", cfu=-2),
                                        dict(graad="B", methode="lucht")])
    def test_ongeldig(self, invoer):
        assert evalueer("monitoring_viabel", invoer) == ONG


# ---------------- A1-EM-03 ----------------
class TestOpvolging:
    @pytest.mark.parametrize("uitkomst,acties", [
        ("actie_excursie", ["root_cause_onderzoek", "impactbeoordeling_batches", "capa"]),
        ("onderzoeken", ["root_cause_onderzoek"]),
        ("alert_excursie", ["beoordeling_en_opvolging"]),
        ("limiet_niet_vastgelegd", ["limiet_vastleggen_risicobeoordeling"]),
        ("binnen_limieten", []), ("geen_signaal", []), ("geen_limiet", []),
    ])
    def test_acties(self, uitkomst, acties):
        assert evalueer("opvolging", {"uitkomst": uitkomst}) == {"acties": acties}

    @pytest.mark.parametrize("uitkomst", ["conform", "ongeldige_invoer", "parameter_ontbreekt", "", None, 3])
    def test_ongeldig(self, uitkomst):
        assert evalueer("opvolging", {"uitkomst": uitkomst}) == ONG

    def test_ontbrekend(self):
        assert evalueer("opvolging", {}) == ONG


# ---------------- A1-EM-04 ----------------
class TestReeksGradeA:
    def test_actie_excursie_gaat_voor(self):
        assert u("reeks_grade_a", tellingen=[0, 30, 0]) == "actie_excursie"
        assert u("reeks_grade_a", tellingen=[30]) == "actie_excursie"  # ook zonder drempel

    def test_29_is_geen_actie(self):
        assert u("reeks_grade_a", tellingen=[29], drempel_opeenvolgend=2) == "geen_signaal"

    def test_parameter_ontbreekt(self):
        assert u("reeks_grade_a", tellingen=[1, 1, 1]) == "parameter_ontbreekt"
        assert u("reeks_grade_a", tellingen=[1, 1], drempel_opeenvolgend=None) == "parameter_ontbreekt"

    def test_opeenvolgend(self):
        assert u("reeks_grade_a", tellingen=[0, 1, 2, 0], drempel_opeenvolgend=2) == "onderzoeken"
        assert u("reeks_grade_a", tellingen=[1, 0, 1, 0, 1], drempel_opeenvolgend=2) == "geen_signaal"
        assert u("reeks_grade_a", tellingen=[1, 1, 0, 1, 1, 1], drempel_opeenvolgend=3) == "onderzoeken"
        assert u("reeks_grade_a", tellingen=[1, 1, 0, 1, 1], drempel_opeenvolgend=3) == "geen_signaal"
        assert u("reeks_grade_a", tellingen=[0, 0, 0], drempel_opeenvolgend=2) == "geen_signaal"

    @pytest.mark.parametrize("invoer", [
        dict(tellingen=[], drempel_opeenvolgend=2),
        dict(tellingen=[1, -1], drempel_opeenvolgend=2),
        dict(tellingen=[1, 1], drempel_opeenvolgend=1),
        dict(tellingen=[1, 1], drempel_opeenvolgend=True),
        dict(tellingen=[1, True], drempel_opeenvolgend=2),
        dict(tellingen=[1, 1.0], drempel_opeenvolgend=2),
        dict(tellingen="1,1", drempel_opeenvolgend=2),
        dict(tellingen=[50, -1]),  # validatie gaat voor actie_excursie
        dict(tellingen=[50], drempel_opeenvolgend=0),
        dict(drempel_opeenvolgend=2),
    ])
    def test_ongeldig(self, invoer):
        assert evalueer("reeks_grade_a", invoer) == ONG


# ---------------- Algemeen ----------------
def test_onbekende_beslissing():
    assert evalueer("bestaat_niet", {}) == ONG
    assert evalueer(None, {}) == ONG


def test_invoer_geen_dict():
    assert evalueer("classificatie", None) == ONG
    assert evalueer("requalificatie", []) == {"uitkomst": "ongeldige_invoer", "vervaldatum": None}


def test_limieten_uit_yaml():
    import annex1
    assert annex1.TABELLEN["tabel_5"]["waarden"]["A"]["operatie_5_0"] == 29
