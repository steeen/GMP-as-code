# Referentie-implementatie (Python)

Onafhankelijke implementatie van tak 1 van EU GMP Annex 1 (2022): classificatie en
environmental monitoring. Ze dient als controle voor de DMN-implementatie en is
uitsluitend geschreven vanuit:

- `register/annex1.yaml`: de eisen en hun regels;
- `bron/tabellen.yaml`: de limietwaarden (bij het laden ingelezen, niet in de code vastgezet).

## Gebruik

```python
from annex1 import evalueer

evalueer("classificatie", {"graad": "A", "toestand": "rust", "grootte": "0.5", "concentratie": 3520})
# {'uitkomst': 'conform'}
evalueer("requalificatie", {"graad": "B", "datum_laatste": "2025-08-31", "datum_evaluatie": "2026-01-10"})
# {'uitkomst': 'geldig', 'vervaldatum': '2026-02-28'}
evalueer("opvolging", {"uitkomst": "actie_excursie"})
# {'acties': ['root_cause_onderzoek', 'impactbeoordeling_batches', 'capa']}
```

Beslissingen: `classificatie` (A1-CLS-01), `kwalificatie` (A1-QUAL-01), `requalificatie`
(A1-REQ-01), `clean_up` (A1-CU-01), `monitoring_deeltjes` (A1-EM-01), `monitoring_viabel`
(A1-EM-02), `opvolging` (A1-EM-03), `reeks_grade_a` (A1-EM-04).

Ongeldige invoer gooit nooit een exceptie, maar geeft `{"uitkomst": "ongeldige_invoer"}`
(bij `requalificatie` met `"vervaldatum": None`).

## Draaien

Vereist Python 3.9+ en PyYAML (en pytest voor de tests).

```bash
cd referentie
python -m pytest -q test_annex1.py
```

## Interpretaties

- Gehele getallen moeten echte `int` zijn: `bool`, `float` (ook `1.0`) en strings zijn ongeldig.
  Alleen `minuten` bij `clean_up` mag een niet-geheel getal zijn (register: "getal >= 0").
- Een optioneel veld met waarde `None` telt als niet gegeven. Onbekende extra velden worden genegeerd.
- Datums moeten exact `JJJJ-MM-DD` zijn.
- Het soort lege cel ('not specified' of 'not predetermined') wordt uit de tekst van de
  toelichting afgeleid, niet uit de voetnootletter (die verschilt tussen tabel 1 en tabel 5).
- Waar een regel "stop" zegt (A1-EM-01 stap 3, A1-EM-02 stap 3), worden latere controles op
  parameters niet meer uitgevoerd; de typevalidatie van stap 1 gebeurt wel altijd eerst.
