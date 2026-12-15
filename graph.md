# Graaf — Tak 1: Annex 1, cleanroomclassificatie en environmental monitoring

Status: **uitgevoerd** (akkoord Steven 2026-12-13; zie progress.md en checks.md)

## Bevestigde regels voor volgende takken

- Het register is de enige specificatie; implementaties lezen niets anders.
- Twee onafhankelijke implementaties (DMN + Python), gebouwd zonder elkaars code of de testcases te zien.
- Limietwaarden staan op één plek (`bron/`); DMN-waarden worden in een test tegen die bron gecontroleerd.
- Elke vergelijking krijgt een mutatietest: een opzettelijke fout moet een fail opleveren.
- Bedrijfsparameters en open normen worden nooit stil ingevuld.
Niveau: **Groot** (meerdere deliverables, meerdere sessies, objectief controleerbaar)

## Invoer

| Veld | Invulling |
|---|---|
| Taak | Een afgebakend stuk van EU GMP Annex 1 (2022) omzetten naar een eisenregister, uitvoerbare regels en testcases, met volledige traceerbaarheid naar de brontekst |
| Scope | §4.27–4.32 (classificatie, Tabel 1 en 2, requalificatie-intervallen) en §9.9–9.17 + §9.30 (alert- en actielimieten, Tabel 5 en 6, reactie op excursies) |
| Buiten scope | Rest van Annex 1, CCS-inhoud, de bepaling van bedrijfseigen alertniveaus (blijft invoerparameter) |
| Deliverable | Map `gmp-als-code/` met register, regels, referentie-implementatie, testcases, traceerbaarheidsmatrix en README |
| Locatie | GitHub: `steeen/gmp-als-code` |
| Bron | EudraLex Vol. 4, Annex 1, versie 22-08-2022: https://health.ec.europa.eu/system/files/2022-08/20220825_gmp-an1_en_0.pdf |
| Toegestane wijzigingen | Alleen bestanden binnen `gmp-als-code/`. Niets publiceren of naar GitHub pushen zonder akkoord |
| Limiet | Maximaal 3 herstelpogingen per node; stopt de run, dan status en resterende stappen in progress.md |

## Acceptatiecriteria

1. Elke limietwaarde in het register is identiek aan de officiële PDF (gecontroleerd in code tegen de tekst uit de PDF zelf).
2. Elke eis heeft een type (numerieke limiet, termijn, beslislogica, procesvereiste, open norm) en verwijst naar een paragraaf die in de bronextractie voorkomt.
3. Elke uitvoerbare eis heeft minstens 3 testcases: onder, op en boven de grens.
4. Twee onafhankelijke implementaties (DMN en Python) geven op 100 % van de testcases dezelfde uitkomst.
5. De traceerbaarheidsmatrix (eis → paragraaf → regel → testcases) wordt gegenereerd uit code en heeft geen lege cellen.
6. Open normen en bedrijfsparameters (alertniveaus, grade D in operation, strengere CCS-limieten) staan expliciet als niet-uitvoerbaar of als invoerparameter, nooit stil ingevuld.

## Nodes

| Node | Invoer | Uitvoer | Controle |
|---|---|---|---|
| **N1 Bronextractie** | Officiële PDF | `bron/annex1_extract.md` (letterlijke paragrafen in scope) en `bron/tabellen.yaml` (Tabel 1, 2, 5, 6 met voetnoten) | Code haalt de tekst opnieuw uit de PDF en vergelijkt elke waarde; onleesbare cellen (grade A in Tabel 6) worden via een render van de pagina geverifieerd en anders als `unresolved` gemarkeerd |
| **N2 Eisenregister** | N1 | `register/annex1.yaml` met atomaire eisen (schema volgens de OSCAL-structuur: catalogus → controle → parameter) | Schemavalidatie in code; elke `bron`-verwijzing bestaat in N1; elke tabelcel uit N1 komt in precies één eis terecht |
| **N3 Testcases** | N2 | `tests/cases.yaml` met fictieve meetdata en verwachte uitkomst per eis | Code telt: ≥3 cases per uitvoerbare eis, inclusief grenswaarden en randgevallen (grade D in operation, ≥5 µm in grade A, groei in grade A) |
| **N4 DMN-regels** | N2 | `regels/*.dmn` + `regels/dmn_engine.py` (pyDMNrules) | Laadt; draait alle cases uit N3; DMN-waarden gelijk aan `bron/` |
| **N5 Python-referentie** | N2 | `referentie/annex1.py` + pytest | Gebouwd zonder N4 te zien; pytest draait alle cases uit N3 |
| **N6 Vergelijking** | N3, N4, N5 | `checks/vergelijking.csv` | Diff in code: 0 verschillen tussen N4, N5 en de verwachte uitkomst |
| **N7 Traceerbaarheid en README** | N2, N4, N6 | `traceerbaarheid.csv`, `README.md` | Matrix gegenereerd in code, geen lege cellen; README beschrijft gebruik en grenzen |

## Verbindingen

```
N1 → N2 → N3 ─┐
         ├→ N4 ─┼→ N6 → N7
         └→ N5 ─┘
```

N4 en N5 lopen parallel en zien elkaars code niet: zo is N5 een echte onafhankelijke controle op N4.

## Deterministisch in code (geen modeloordeel)

- Waarden uit de PDF vergelijken met het register
- Verwijzingen en schema valideren
- Testcases tellen
- Uitkomsten van N4 en N5 vergelijken
- De traceerbaarheidsmatrix opbouwen

## Beslist bij akkoord (2026-12-13)

1. Locatie: direct op GitHub.
2. Regeltaal: DMN (Catala niet installeerbaar in de werkomgeving, geen meerwaarde voor limiettabellen).
3. Graaf goedgekeurd, inclusief subagents voor N4 en N5.
