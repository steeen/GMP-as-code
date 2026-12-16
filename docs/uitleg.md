# GMP als code — uitleg bij tak 1: EU GMP Annex 1

Dit document legt uit wat het project doet. Het behandelt drie dingen: wat Annex 1 zegt over cleanroomclassificatie en environmental monitoring, hoe die tekst naar beslislogica vertaald is, en hoe het geheel technisch werkt en zichzelf controleert.

![Overzicht van het project](overzicht.svg)

> Leer- en demonstratieproject, geen gevalideerd GxP-systeem. Het vervangt de brontekst, de Contamination Control Strategy en het oordeel van QA niet.

## 1. De wetgeving

### Juridische plaats

EU-richtlijn 2017/1572 verplicht fabrikanten van geneesmiddelen om GMP toe te passen. EudraLex Volume 4 is de richtlijn die invult wat dat concreet betekent. **Annex 1** is het deel voor steriele producten. De herziene versie van 22 augustus 2022 geldt sinds 25 augustus 2023.

Het centrale idee van de herziening is de **Contamination Control Strategy (CCS)**: elk bedrijf onderbouwt zelf hoe het contaminatie beheerst. De tabellen in Annex 1 zijn de buitengrenzen daarvan, niet het volledige verhaal.

### Graden en toestanden

| Graad | Waar | Voorbeeld |
|---|---|---|
| A | Kritieke zone, product of steriele oppervlakken liggen open | Vullen, stoppen plaatsen |
| B | Achtergrond rond grade A bij aseptische bereiding | Cleanroom rond de isolator of RABS |
| C, D | Minder kritieke stappen | Bereiding van oplossingen, onderdelen wassen |

Elke graad wordt in twee toestanden beoordeeld: **in rust** (de installatie draait, zonder mensen of activiteit) en **in operatie** (normaal werk).

### Twee momenten, daarom twee paar tabellen

| | Hoofdstuk 4: kwalificatie | Hoofdstuk 9: monitoring |
|---|---|---|
| Vraag | Kan de ruimte de graad halen? | Blijft ze die halen, dag na dag? |
| Totale deeltjes | Tabel 1 (§4.27) | Tabel 5 (§9.15) |
| Viabele contaminatie | Tabel 2 (§4.31) | Tabel 6 (§9.30) |
| Frequentie | Requalificatie: A en B elke 6, C en D elke 12 maanden (§4.32) | Continu voor grade A (§9.17), anders volgens plan |

Een opvallend verschil: voor deeltjes ≥ 5 µm in grade A staat in Tabel 1 "not specified", terwijl Tabel 5 bij monitoring wel een limiet van 29 per m³ geeft. Grote deeltjes zijn bij monitoring een vroeg signaal van een probleem, zoals een lek in een filter of een operator te dicht bij het product.

### Alert en actie (§9.9–9.13)

- **Actielimieten:** Tabel 5 en 6 geven het maximum. Een bedrijf mag strengere limieten hanteren.
- **Alertniveaus:** die legt het bedrijf zelf vast, op basis van kwalificatiedata en trends. Annex 1 geeft er geen getal voor.
- **Actie-excursie:** root-cause-onderzoek, impactbeoordeling (inclusief de batches die tussen monitoring en rapportering gemaakt zijn) en CAPA.
- **Alert-excursie:** beoordeling en opvolging.
- **Grade A microbieel:** "no growth". Elke kolonie leidt tot een onderzoek.

## 2. Van tekst naar logica

Bij het vertalen moesten keuzes gemaakt worden die de tekst niet expliciet maakt. In een bedrijf zou QA precies deze keuzes moeten goedkeuren.

| Tekst in Annex 1 | Vertaald als | Reden |
|---|---|---|
| "Maximum permitted" | ≤ limiet = conform | Een maximum mag bereikt worden |
| "No growth" | limiet 0, elke telling ≥ 1 is een excursie | Letterlijke betekenis |
| "Not specified" (voetnoot a) | uitkomst `geen_limiet_ccs` | Optioneel: alleen als de CCS of trends het vragen |
| "Not predetermined" (voetnoot b) | uitkomst `limiet_niet_vastgelegd`, tenzij een bedrijfslimiet is opgegeven | De fabrikant **moet** zelf een limiet vastleggen |
| "6 months", "12 months" | kalendermaanden; bestaat de dag niet, dan de laatste dag van die maand | Annex 1 definieert het niet: interpretatie |
| "Consecutive or regular" lage tellingen ≥ 5 µm in grade A | alleen het opeenvolgende patroon is uitvoerbaar, met een drempel als bedrijfsparameter | "Regular" is een open norm en blijft een oordeel van QA |

Het onderscheid tussen voetnoot (a) en (b) toont waarom formaliseren nuttig is. In de tabel zien beide eruit als een lege cel, maar juridisch betekenen ze iets anders. Code dwingt je om dat verschil expliciet te maken.

### Wat niet uitvoerbaar is

Drie eisen staan in het register zonder uitvoerbare regel. Ze zijn er voor de volledige traceerbaarheid.

| Eis | Waarom niet uitvoerbaar |
|---|---|
| A1-EM-05: alert- en actieniveaus instellen | Bedrijfseigen keuze; wordt als parameter aan de regels meegegeven |
| A1-EM-06: trends bewaken | Vraagt een periodieke trendanalyse; alleen het opeenvolgende patroon zit in A1-EM-04 |
| A1-EM-07: continue monitoring grade A | Systeemeis voor het monitoringsysteem, te toetsen bij de kwalificatie |

## 3. Technisch

### Lagen

```
bron/tabellen.yaml    wat Annex 1 zegt (alleen data)
register/annex1.yaml  wat de regel betekent (specificatie, ≈ URS)
regels/*.dmn          uitvoering in DMN-beslistabellen (implementatie 1)
referentie/annex1.py  onafhankelijke uitvoering in Python (implementatie 2)
tests/cases.yaml      241 cases met verwachte uitkomst (≈ OQ)
checks/               vergelijking en traceerbaarheidsmatrix
```

De limietwaarden staan op één plek (`bron/`). De DMN-bestanden zijn daaruit gegenereerd en een test controleert dat de getallen gelijk blijven. De Python-referentie leest ze rechtstreeks in.

### DMN

DMN (Decision Model and Notation) is een standaard van de Object Management Group voor beslistabellen. Een QA-medewerker kan de tabellen lezen zonder programmeerkennis, bijvoorbeeld in Camunda Modeler of op [demo.bpmn.io/dmn](https://demo.bpmn.io/dmn). Het project gebruikt twee soorten tabellen:

- **UNIQUE:** precies één rij mag passen. Zo zijn de Annex 1-tabellen nagebouwd: één rij per cel.
- **FIRST:** de eerste passende rij wint, van boven naar onder. Zo is de stappenvolgorde uit het register gebouwd.

De engine is [pyDMNrules](https://pypi.org/project/pyDMNrules/). Python doet alleen wat in een beslistabel onhandig is: de invoer controleren, een aantal maanden bij een datum optellen en de langste reeks tellingen bepalen.

### Voorbeeld: één meting van begin tot eind

Grade C, luchtstaal, 51 CFU/m³. Het bedrijf heeft een alertniveau van 50. De beslissing loopt door drie gekoppelde tabellen in `regels/a1_em_02_viabel.dmn`.

1. **Tabel 6 – actielimiet viabel** (UNIQUE): de rij C + lucht geeft `tabellimiet = 100`.
2. **Effectieve actielimiet** (FIRST):
    - geen limiet in de tabel → `geen_limiet`
    - grade A met een alertniveau of strengere limiet → `ongeldige_invoer` (bij "no growth" is een alertniveau zinloos)
    - strengere limiet hoger dan de tabellimiet → `ongeldige_invoer` (een bedrijf mag niet ruimer zijn dan Annex 1)
    - anders → actielimiet = 100
3. **Monitoring viabel** (FIRST):
    - alertniveau hoger dan de actielimiet → `ongeldige_invoer`
    - cfu > actielimiet → `actie_excursie`
    - cfu > alertniveau → **`alert_excursie`**: 51 > 50, dus hier stopt het
    - anders → `binnen_limieten`
4. **Opvolging** (§9.13) zet `alert_excursie` om in de vereiste actie `beoordeling_en_opvolging`.

In Python:

```python
import sys; sys.path.insert(0, "regels")
from dmn_engine import evalueer

evalueer("monitoring_viabel", {"graad": "C", "methode": "lucht", "cfu": 51, "alertniveau": 50})
# {'uitkomst': 'alert_excursie'}
evalueer("opvolging", {"uitkomst": "alert_excursie"})
# {'acties': ['beoordeling_en_opvolging']}
```

## 4. Hoe het project zichzelf controleert

Het project is opgebouwd op de manier die je in GAMP 5 en Computer Software Assurance (CSA) terugvindt.

| CSV-begrip | In dit project |
|---|---|
| URS | Het register: elke eis met bron en precieze betekenis |
| Geconfigureerd systeem | De DMN-tabellen |
| OQ-testscripts | 241 testcases met verwachte uitkomst: elke limiet net eronder, erop en net erboven, plus randgevallen |
| Onafhankelijke verificatie | Een tweede implementatie in Python, gebouwd zonder de DMN-versie of de testcases te zien |
| Challenge test | Mutatietest: een opzettelijk foute limiet moet een fout opleveren |
| Traceerbaarheidsmatrix | `traceerbaarheid.csv`, automatisch gegenereerd na elke wijziging |
| Validatierapport | `checks.md`: oordeel en bewijs per controle |

### Resultaat

- Beide implementaties geven op alle 241 cases dezelfde, verwachte uitkomst.
- De mutatietest werkt: een fout in een DMN-cel en een fout in de brontabel werden allebei opgemerkt.

### Zwakke plek

Is een waarde in de brontabel fout, dan zijn alle lagen het daarover eens, want ze vertrekken van dezelfde bron. Alleen een controle tegen de officiële PDF vangt dat op. Die controle staat nog open (zie `checks.md`).

## 5. In de praktijk

Een environmental monitoring system (EMS) zou zijn meetresultaten naar deze regels sturen. Elke excursie wordt dan automatisch geclassificeerd en de vereiste acties komen meteen in het eQMS terecht, met een verwijzing naar de paragraaf in Annex 1. Daarvoor moet het geheel eerst zelf gevalideerd zijn als GxP-systeem.

## Bron

EudraLex Volume 4, Annex 1: Manufacture of Sterile Medicinal Products, versie 22-08-2022. [Officiële PDF](https://health.ec.europa.eu/system/files/2022-08/20220825_gmp-an1_en_0.pdf).
