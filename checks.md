# Controles — Tak 1: Annex 1

Laatst uitgevoerd: 2026-12-15

| Node | Eis | Oordeel | Bewijs |
|---|---|---|---|
| N1 | Tabellen volledig: elke cel een getal of een lege cel met toelichting | pass | `python checks/check_register.py` → PASS |
| N1 | Interne consistentie (0,5 µm gelijk in tabel 1 en 5; tabel 2 = tabel 6 voor B–D) | pass | idem |
| N1 | Waarden identiek aan de officiële PDF | **unresolved** | PDF niet bereikbaar vanuit de werkomgeving (`health.ec.europa.eu` geblokkeerd in de cloud en op de laptop). De waarden komen uit webtoegang tot dezelfde PDF |
| N1 | Grade A-rij van tabel 2 en tabel 6 (alle cellen 'no growth') | **unresolved** | Alleen 'No growth' leesbaar in de tekstlaag; te verifiëren op een render van de pagina |
| N2 | Schema geldig, unieke id's, types bekend | pass | `python checks/check_register.py` → PASS (11 eisen, 8 uitvoerbaar) |
| N2 | Elke bronparagraaf staat in de bronextractie | pass | idem |
| N2 | Elke tabel en termijn hoort bij precies één eis | pass | idem |
| N3 | ≥ 3 cases per uitvoerbare eis | pass | `python checks/check_cases.py` → PASS (241 cases) |
| N3 | Elke numerieke cel: case onder (indien > 0), op en boven de limiet | pass | idem |
| N4 | DMN laadt en draait | pass | `regels/`: `pytest -q test_smoke.py` → 30 passed; de smoke-test controleert ook dat de getallen in de DMN gelijk zijn aan `bron/tabellen.yaml` |
| N4 | DMN opent in Camunda Modeler / dmn-js | **unresolved** | Alleen XML-geldigheid, namespace en laden in pyDMNrules gecontroleerd; niet geopend in een modeler |
| N5 | Referentie draait | pass | `referentie/`: `pytest -q` → 101 passed |
| N6 | 0 verschillen tussen DMN, referentie en verwacht | pass | `python checks/vergelijk.py` → 241 pass, 0 fail; details in `checks/vergelijking.csv` |
| N6 | De vergelijking vangt echte fouten op (mutatietest) | pass | Mutatie 1: één DMN-uitvoercel 352000 → 352500 → 1 fail (A1-CLS-01-012). Mutatie 2: tabel 6 C lucht 100 → 101 in `tabellen.yaml` → 2 fails (A1-EM-02-022, -043). Beide in een wegwerpkopie |
| N7 | Traceerbaarheidsmatrix zonder lege cellen | pass | `python checks/traceerbaarheid.py` → PASS (11 eisen) |

## Bekende zwakte in de controleketen

De Python-referentie en de testgenerator lezen allebei `bron/tabellen.yaml`. Een fout in die brontabel wordt in N6 alleen opgemerkt omdat de DMN een eigen kopie van de waarden heeft (mutatie 2). Is de DMN gegenereerd uit dezelfde foute tabel, dan ziet N6 de fout niet. De enige echte bescherming tegen een foute bronwaarde is de open N1-controle tegen de PDF.

## Mislukte pogingen

- N1, poging 1: PDF downloaden vanuit de cloud-werkruimte → geweigerd door de netwerkproxy (403).
- N1, poging 2: PDF downloaden vanuit de omgeving op de laptop → ook geweigerd (domein niet op de allowlist).
- N6, eerste mutatietest: beide mutaties raakten niets (één kwam in een `<description>`, de andere vond haar doeltekst niet). Na correctie gaven ze de verwachte fails.
