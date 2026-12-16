# GMP als code — EU GMP Annex 1 als uitvoerbare regels

Dit project zet een afgebakend deel van EU GMP Annex 1 (2022) om in een eisenregister, uitvoerbare beslisregels en testcases. Van elke uitkomst is te herleiden uit welke paragraaf ze komt. Dit is **tak 1**: cleanroomclassificatie en environmental monitoring.

![Overzicht van het project](docs/overzicht.svg)

Uitleg over de wetgeving, de vertaalkeuzes en de techniek: [docs/uitleg.md](docs/uitleg.md) (ook als [pdf](docs/uitleg.pdf)).

> Dit is een leer- en demonstratieproject, geen gevalideerd GxP-systeem. Het vervangt de brontekst, de CCS en het oordeel van QA niet.

## Wat is er gedekt

| Eis | Onderwerp | Bron | Uitvoerbaar |
|---|---|---|---|
| A1-CLS-01 | Classificatie op totale deeltjes (Tabel 1) | §4.27 | ja |
| A1-QUAL-01 | Microbiële limieten tijdens kwalificatie (Tabel 2) | §4.31 | ja |
| A1-REQ-01 | Maximaal requalificatie-interval (6 / 12 maanden) | §4.32 | ja |
| A1-CU-01 | Clean-up naar rustlimieten (< 20 min, richtwaarde) | §4.29 | ja |
| A1-EM-01 | Monitoring totale deeltjes: actie- en alertniveau (Tabel 5) | §9.9, 9.10, 9.15 | ja |
| A1-EM-02 | Monitoring viabele contaminatie (Tabel 6) | §9.9, 9.10, 9.30 | ja |
| A1-EM-03 | Opvolging na een excursie | §9.13 | ja |
| A1-EM-04 | Reeks lage tellingen ≥ 5 µm in grade A | Tabel 5, noot 2 | ja, met bedrijfsparameter |
| A1-EM-05 | Alert- en actieniveaus instellen en herzien | §9.9, 9.10 | nee: open norm |
| A1-EM-06 | Trends bewaken | §9.11 | nee: open norm |
| A1-EM-07 | Continue monitoring grade A met alarm | §9.17 | nee: systeemeis |

De volledige keten eis → paragraaf → regel → testcases → resultaat staat in [`traceerbaarheid.csv`](traceerbaarheid.csv).

## Opbouw

```
bron/          tabellen en paragrafen uit Annex 1 (de limietwaarden staan alleen hier)
register/      eisenregister: per eis de bron, het type en de precieze regel (structuur naar NIST OSCAL)
regels/        DMN 1.3-beslistabellen, uitgevoerd met pyDMNrules  (implementatie 1)
referentie/    onafhankelijke implementatie in gewone Python        (implementatie 2)
tests/         generator en 241 testcases met verwachte uitkomst
checks/        controlescripts en de vergelijking van beide implementaties
graph.md       werkplan als graaf van nodes met controles
checks.md      oordeel en bewijs per controle
progress.md    voortgang, beslissingen en open punten
```

De DMN-bestanden zijn te openen in [Camunda Modeler](https://camunda.com/download/modeler/) of op [demo.bpmn.io](https://demo.bpmn.io/dmn). Een QA-medewerker kan er de limieten en de beslislogica rechtstreeks in lezen.

## Waarom twee implementaties

De DMN-regels en de Python-referentie zijn los van elkaar gebouwd, elk alleen vanuit het register. Beide moeten op alle testcases dezelfde uitkomst geven als verwacht. Een fout in één van de twee wordt zo zichtbaar, wat een mutatietest ook bevestigde (zie `checks.md`).

## Draaien

Vereist: Python 3.11 of hoger.

```bash
pip install pyyaml pyDMNrules pytest

python checks/check_register.py        # N1 + N2: tabellen en register
python tests/genereer_cases.py         # N3: testcases opnieuw genereren
python checks/check_cases.py           # N3: dekking van de testcases
python checks/vergelijk.py             # N6: DMN vs referentie vs verwacht
python checks/traceerbaarheid.py       # N7: traceerbaarheidsmatrix
```

Een beslissing aanroepen:

```python
import sys; sys.path.insert(0, "regels")
from dmn_engine import evalueer

evalueer("monitoring_deeltjes",
         {"graad": "B", "toestand": "operatie", "grootte": "0.5",
          "concentratie": 120000, "alertniveau": 100000})
# {'uitkomst': 'alert_excursie'}

evalueer("opvolging", {"uitkomst": "actie_excursie"})
# {'acties': ['root_cause_onderzoek', 'impactbeoordeling_batches', 'capa']}
```

## Grenzen

- De limietwaarden zijn overgenomen uit de officiële PDF via webtoegang. De controle in code tegen de PDF zelf staat nog open, net als de bevestiging van de grade A-rij van Tabel 2 en 6 (zie `checks.md`).
- Bedrijfseigen keuzes blijven invoer: alertniveaus, strengere actielimieten, limieten voor grade D in operatie en de drempel voor "opeenvolgende tellingen". Ze worden nooit stil ingevuld.
- Open normen (trendanalyse, het instellen van alertniveaus) staan in het register voor de traceerbaarheid, maar worden niet uitgevoerd.

## Bron

EudraLex Volume 4, Annex 1: Manufacture of Sterile Medicinal Products, versie 22-08-2022. [Officiële PDF](https://health.ec.europa.eu/system/files/2022-08/20220825_gmp-an1_en_0.pdf).
