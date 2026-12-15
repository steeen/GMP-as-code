# regels/ — EU GMP Annex 1 (tak 1) als DMN-beslistabellen (node N4)

Eén van twee onafhankelijke implementaties van `register/annex1.yaml`. Alle limietwaarden en alle
beslislogica die naar een uitkomst leidt, staan in DMN 1.3-beslistabellen die een QA-medewerker kan
lezen in Camunda Modeler of op demo.bpmn.io. Python zorgt alleen voor de invoervalidatie en een paar
berekeningen die je in een beslistabel niet goed kwijt kunt.

## Welk bestand implementeert welke eis

| Bestand | Eis (register-id) | `beslissing` | Beslistabellen (volgorde van uitvoering) |
|---|---|---|---|
| `a1_cls_01_classificatie.dmn` | A1-CLS-01 | `classificatie` | Tabel 1 - classificatielimiet (UNIQUE) → Classificatie (FIRST) |
| `a1_qual_01_kwalificatie.dmn` | A1-QUAL-01 | `kwalificatie` | Tabel 2 - kwalificatielimiet (UNIQUE) → Kwalificatie (FIRST) |
| `a1_req_01_requalificatie.dmn` | A1-REQ-01 | `requalificatie` | Maximaal requalificatie-interval (UNIQUE) → [Python: + N maanden] → Requalificatiestatus (FIRST) |
| `a1_cu_01_clean_up.dmn` | A1-CU-01 | `clean_up` | Richtwaarde clean-up → Clean-up (FIRST) |
| `a1_em_01_04_deeltjes.dmn` | A1-EM-01 | `monitoring_deeltjes` | Tabel 5 - monitoringlimiet (UNIQUE) → Effectieve actielimiet deeltjes (FIRST) → Monitoring totale deeltjes (FIRST) |
| `a1_em_01_04_deeltjes.dmn` | A1-EM-04 | `reeks_grade_a` | Reeks-parameters → Tabel 5 - monitoringlimiet → Reeks lage tellingen grade A (FIRST) |
| `a1_em_02_viabel.dmn` | A1-EM-02 | `monitoring_viabel` | Tabel 6 - actielimiet viabel (UNIQUE) → Effectieve actielimiet viabel (FIRST) → Monitoring viabel (FIRST) |
| `a1_em_03_opvolging.dmn` | A1-EM-03 | `opvolging` | Opvolging (FIRST, laatste regel `-` = andere waarde) |

A1-EM-05, A1-EM-06 en A1-EM-07 zijn in het register `uitvoerbaar: false` en hebben geen DMN.

Waarom zo opgebouwd:
- **Opzoektabellen (UNIQUE)** zijn één-op-één de Annex 1-tabellen. Elke cel is een regel, met een
  toelichting (bron, eenheid, of waarom de cel leeg is). Een lege cel geeft `tabellimiet = null` en een
  `celstatus` (`not_specified_a`, `not_predetermined_b`, `not_predetermined_a`, `geen_limiet_in_tabel`),
  zodat 'not specified' en 'not predetermined' verschillende uitkomsten kunnen krijgen.
- **Logicatabellen (FIRST)** volgen de genummerde stappen uit het register, van boven naar onder. De
  toelichting per regel noemt de stap. Een cel als `<= tabellimiet` vergelijkt met de uitvoer van de
  opzoektabel; gelijk aan de limiet is dus conform. `null` / `not(null)` testen of een optioneel veld
  ontbreekt of gegeven is.
- A1-EM-01 en A1-EM-04 delen één Tabel 5, zodat de actielimiet 29 (grade A, 5 µm, operatie) maar op
  één plaats staat. De tabel "Reeks-parameters" legt in DMN vast welke cel A1-EM-04 gebruikt.
- De clean-up-richtwaarde (20 min) en de requalificatie-intervallen (6/12 maanden) staan ook in
  aparte DMN-tabellen, niet als losse getallen in de logica.

## Wat in DMN zit en wat in Python (`dmn_engine.py`)

In DMN: alle limietwaarden (Tabel 1, 2, 5, 6, de termijnen) en alle beslislogica: vergelijken met de
limiet, de keuze van de effectieve actielimiet, 'bedrijfslimiet ruimer dan de tabel' → ongeldige_invoer,
alertniveau > actielimiet → ongeldige_invoer, grade A + alert/strengere limiet bij viabel → ongeldige_invoer,
evaluatiedatum vóór datum_laatste → ongeldige_invoer, de vervaldatum leeg bij ongeldige invoer,
de reeksdrempel, de opvolgacties in vaste volgorde en 'andere waarde → ongeldige_invoer'.

In Python, en alleen dit:
1. **Invoervalidatie volgens de invoerdomeinen van het register** (→ `ongeldige_invoer`): verplichte
   velden aanwezig; graad/toestand/grootte/methode uit de toegelaten lijst (voor `kwalificatie` zonder
   `handschoen`, zoals het register zegt); gehele getallen ≥ 0; `bedrijfslimiet` > 0; `drempel_opeenvolgend`
   ≥ 2; `tellingen` een niet-lege lijst; datums als geldige ISO-datum `JJJJ-MM-DD`; `minuten` een eindig
   getal ≥ 0.
2. **datum_laatste + N kalendermaanden** (laatste dag van de maand als de dag niet bestaat). N komt uit
   de DMN-tabel "Maximaal requalificatie-interval". Daardoor zijn het twee DMN-aanroepen.
3. **max_telling en langste_reeks_boven_nul** uit de lijst `tellingen` (pyDMNrules werkt met enkelvoudige
   waarden per kolom; lijstfuncties zitten niet in zijn S-FEEL).
4. **Orkestratie**: per beslissing staat in `KETENS` welk bestand en welke tabellen in welke volgorde
   draaien. `decideTables` van pyDMNrules volgt de `informationRequirement`s niet zelf; de volgorde
   in `KETENS` is dezelfde als in de DRD.

Bewust níet in DMN, met de reden:
- **Type- en domeinvalidatie.** In DMN zou dat een catch-all-regel per tabel vragen. Ook crasht de
  FEEL-parser van pyDMNrules op strings met aanhalingstekens (geen nette fout maar een Python-exceptie).
  Daarom laat `opvolging` alleen namen uit `[a-z_]` door tot de DMN; al het andere is sowieso geen bekende
  uitkomst en geeft `ongeldige_invoer`.
- **Datumrekenen.** De opdracht legt dit bij Python. FEEL kan `date + duration("P6M")` wel uitdrukken,
  maar dat is in pySFeel niet getest op het afronden naar het einde van de maand.

## Draaien

```bash
cd regels
python3 -m pytest -q test_smoke.py          # smoke-tests (30 stuks)
python3 -c "from dmn_engine import evalueer; print(evalueer('classificatie', {'graad':'A','toestand':'rust','grootte':'0.5','concentratie':3520}))"
```

Interface: `evalueer(beslissing: str, invoer: dict) -> dict`, zie de docstring in `dmn_engine.py`.
Ongeldige invoer geeft altijd `{"uitkomst": "ongeldige_invoer"}` (requalificatie: `"vervaldatum": None`)
en nooit een exceptie. Een onbekende `beslissing` geeft wel `ValueError`, en een fout van de DMN-engine bij
geldige invoer geeft `DMNFout`: dat is een programmeerfout, die je niet als ongeldige invoer wilt maskeren.

`test_smoke.py` controleert ook dat de getallen in de DMN-opzoektabellen exact gelijk zijn aan
`bron/tabellen.yaml`.

## Bestanden aanpassen

De `.dmn`-bestanden zijn de uitvoerbare bron van waarheid. Ze zijn eenmalig gegenereerd met
`genereer_dmn.py`, uit `bron/tabellen.yaml` (getallen) en de tabeldefinities in dat script (voorkomt
overtypfouten en levert een DRD-layout mee). Dat script draait niet tijdens de evaluatie. Wie een `.dmn`
in de Modeler aanpast, voert dezelfde wijziging in het script door of draait het script niet meer.

## Bekende beperkingen

- De bestanden zijn hier niet in Camunda Modeler of dmn-js geopend; dat kon niet in deze omgeving.
  Gecontroleerd zijn: well-formed XML, unieke id's, DMN 1.3-namespace, DMNDI-shapes en -edges
  (met `dmnElementRef`), en dat pyDMNrules elk bestand foutloos laadt. Openen in de Modeler blijft
  een open controle.
- FEEL-dialect: de cellen gebruiken eenvoudige FEEL (`"A"`, `<= tabellimiet`, `null`, `not(null)`, `-`,
  lijstliteralen). Dat is standaard-DMN, maar Camunda's engine is er niet mee getest.
- In `a1_em_01_04_deeltjes.dmn` heeft "Reeks-parameters" uitvoer met dezelfde naam als de inputData
  `graad`/`toestand`/`grootte`. pyDMNrules werkt met één woordenlijst per bestand, dus dat werkt.
  Strikt DMN-modelleren zou een aparte variabele vragen; in de DRD toont dit als twee bronnen voor Tabel 5.
- Strikte types: `concentratie=1.0` (float) en `minuten="5"` (string) geven `ongeldige_invoer`.
  Gehele getallen moeten Python-`int` zijn (geen `bool`). Datums mogen ISO-strings of `datetime.date` zijn.
- pyDMNrules rekent intern met floats. Voor de hier gebruikte grootteordes (≤ 3 520 000) is dat exact.
- Een vervaldatum na het jaar 9999 kan niet berekend worden en geeft `ongeldige_invoer`.
- Tabel 2- en Tabel 6-waarden voor grade A zijn in de bron als 'onzeker' gemarkeerd (zie
  `bron/tabellen.yaml`). Ze zijn ongewijzigd overgenomen.
