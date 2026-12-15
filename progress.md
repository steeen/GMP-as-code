# Voortgang — Tak 1: Annex 1

Laatst bijgewerkt: 2026-12-15

## Status

| Node | Status | Uitvoer |
|---|---|---|
| N1 Bronextractie | klaar, controle tegen PDF open | `bron/tabellen.yaml`, `bron/annex1_extract.md` |
| N2 Eisenregister | klaar | `register/annex1.yaml` |
| N3 Testcases | klaar | `tests/genereer_cases.py`, `tests/cases.yaml` (241) |
| N4 DMN-regels | klaar, openen in modeler open | `regels/*.dmn`, `regels/dmn_engine.py` |
| N5 Python-referentie | klaar | `referentie/annex1.py` |
| N6 Vergelijking | klaar | `checks/vergelijking.csv` (241/241) |
| N7 Traceerbaarheid en README | klaar | `traceerbaarheid.csv`, `README.md` |

## Beslissingen en wijzigingen in de graaf

- Regeltaal: **DMN 1.3** met pyDMNrules in plaats van Catala (Steven: "meest gepast"). Catala is niet installeerbaar in de werkomgeving en voegt voor limiettabellen niets toe.
- A1-EM-04 verwijst via `gebruikt_limiet_van: A1-EM-01` naar Tabel 5, zodat elke tabel bij precies één eis hoort (acceptatiecriterium ongewijzigd).
- Opslag: direct op GitHub (Steven). Pushen wacht op een lege repo `steeen/gmp-als-code`.

## Open problemen

1. **N1-controle tegen de PDF:** `health.ec.europa.eu` is geblokkeerd. Nodig: de PDF als bijlage of het domein toegestaan.
2. **Grade A-rij van tabel 2 en 6:** bevestigen op een render van de pagina.
3. **DMN in een modeler openen:** visueel controleren in Camunda Modeler of op demo.bpmn.io.
4. **Afwijking tussen de implementaties buiten de testset:** de DMN-engine geeft `ValueError` bij een onbekende `beslissing`, de referentie niet noodzakelijk. Valt buiten het register; eventueel een case toevoegen.

## Volgende stap

- Zodra de repo bestaat: pushen.
- Zodra de PDF beschikbaar is: een controlescript dat de tabellen uit de PDF leest en met `bron/tabellen.yaml` vergelijkt.
- Daarna tak 2 (voorstel: Annex 11 en data integrity, zie het methodiekdocument).
