# Source extract: EU GMP Annex 11 (2011) and 21 CFR Part 11, paragraphs in scope (branch 2)

Sources (official publishers, accessed via web access on 2026-12-17):

- **Annex 11:** EudraLex Volume 4, Annex 11 "Computerised Systems", revision 1, reference SANCO/C8/AM/sl/ares(2010)1064599, in operation since 30 June 2011. [Official PDF](https://health.ec.europa.eu/document/download/8d305550-dd22-4dad-8463-2ddb4a1345f1_en?filename=annex11_01-2011_en.pdf). The [EudraLex Volume 4 page](https://health.ec.europa.eu/medicinal-products/eudralex/eudralex-volume-4_en) still lists "revision January 2011" as the version in force (no final revised Annex 11 published).
- **Part 11:** 21 CFR Part 11 "Electronic Records; Electronic Signatures", [eCFR](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-11), up to date as of 2026-12-15 (Part 11 last amended 88 FR 13018, 2023).

Status: **a summary per paragraph in our own words**, not the verbatim text. The verbatim texts are in [`source/official/annex11_2011.txt`](official/annex11_2011.txt) and [`source/official/cfr21_11.txt`](official/cfr21_11.txt); paragraph ids and quotes are checked against them by `checks/check_extracts_official.py`.

Paragraph ids (first column) are used verbatim in `register/annex11_part11.yaml` → `source.paragraph`:

- `A11 P1`–`A11 P3`: the three **unnumbered** paragraphs of the Annex 11 Principle, numbered by us in document order.
- `A11 n` / `A11 n.m` / `A11 14(a)`: Annex 11 section numbers as printed. Section headings that only group sub-paragraphs (3, 4, 7, 8, 12) have no row of their own.
- `P11 11.10`: the introductory text of 11.10 (it carries its own obligation). The following lead-ins have no row of their own and are folded into their sub-rows: 11.10(k) ("Use of appropriate controls over systems documentation") into 11.10(k)(1)–(k)(2); 11.50(a) (the signed record contains the signature information) into 11.50(a)(1)–(a)(3); 11.100(c) (the duty to certify to FDA that electronic signatures are the legally binding equivalent of handwritten signatures) into 11.100(c)(1); the lead-in sentence of 11.200(a), which only introduces (a)(1)–(a)(3), into those rows; and the lead-in of 11.300 (see below). The lead-in of 11.300 sets the scope of 11.300(a)–(e): persons who use electronic signatures based on identification codes combined with passwords. It has no row of its own; how that scope is applied in the register is pending decision D3.
- Part 11 is split to the lowest numbered level (for example `P11 11.200(a)(1)(i)`).

Types: `scope`, `configuration` (checkable on a system configuration export), `interval` (a date check against a company interval), `process` (a procedure or validation activity, checked by QA, not in the configuration), `open norm` (the text leaves the measure to the company, "appropriate", "risk-based", "where appropriate"). A row can have two types.

## EU GMP Annex 11 (2011)

| Paragraph | Content (summarised) | Type |
|---|---|---|
| A11 P1 | The annex applies to all computerised systems used as part of GMP-regulated activities; a computerised system is a set of software and hardware components that together fulfil certain functionalities | scope |
| A11 P2 | The application must be validated and the IT infrastructure must be qualified | process + configuration |
| A11 P3 | When a computerised system replaces a manual operation, product quality, process control and quality assurance must not decrease, and the overall risk of the process must not increase | open norm |
| A11 1 | Apply risk management over the whole life cycle, considering patient safety, data integrity and product quality; the extent of validation and data integrity controls follows a justified, documented risk assessment | open norm |
| A11 2 | Process owner, system owner, Qualified Persons and IT cooperate closely; all personnel have appropriate qualifications, access levels and defined responsibilities | open norm |
| A11 3.1 | Formal agreements with clear responsibilities are needed when third parties (including internal IT) supply, install, configure, integrate, validate, maintain (including remote), modify or retain a system, or for data processing | process |
| A11 3.2 | Supplier competence and reliability are key selection factors; the need for an audit follows a risk assessment | open norm |
| A11 3.3 | The regulated user reviews documentation supplied with commercial off-the-shelf products to check user requirements are met | process |
| A11 3.4 | Quality system and audit information on software suppliers, developers and implemented systems is available to inspectors on request | process |
| A11 4.1 | Validation documentation and reports cover the relevant life-cycle steps; standards, protocols, acceptance criteria, procedures and records are justified by risk assessment | open norm |
| A11 4.2 | Validation documentation includes change control records (where applicable) and reports on deviations found during validation | process |
| A11 4.3 | An up-to-date inventory of relevant systems and their GMP functionality is available; for critical systems an up-to-date description of physical and logical arrangements, data flows, interfaces, hardware and software prerequisites and security measures | process |
| A11 4.4 | User requirements specifications describe the required functions, are based on documented risk assessment and GMP impact, and are traceable through the life cycle | process |
| A11 4.5 | The regulated user takes reasonable steps to ensure the system was developed under an appropriate quality management system; the supplier is assessed appropriately | open norm |
| A11 4.6 | For bespoke or customised systems, a process ensures formal assessment and reporting of quality and performance measures at every life-cycle stage | process |
| A11 4.7 | Evidence of appropriate test methods and scenarios; consider parameter limits, data limits and error handling; automated test tools and environments have documented adequacy assessments | open norm |
| A11 4.8 | When data are transferred to another format or system, validation includes checks that value and meaning are not altered during migration | process |
| A11 5 | Systems exchanging data electronically include appropriate built-in checks for correct and secure entry and processing of data, to minimise risk | process + open norm |
| A11 6 | Critical data entered manually get an additional accuracy check, by a second operator or a validated electronic means; risk management considers criticality and consequences of wrong entries | configuration + open norm |
| A11 7.1 | Data are secured physically and electronically against damage; accessibility, readability and accuracy are checked; access is ensured for the whole retention period | process |
| A11 7.2 | Regular back-ups of all relevant data; integrity, accuracy and ability to restore are checked during validation and monitored periodically | configuration + interval + process |
| A11 8.1 | Clear printed copies of electronically stored data can be obtained | configuration |
| A11 8.2 | For records supporting batch release, printouts can indicate whether any data were changed since original entry | configuration |
| A11 9 | Based on a risk assessment, consider building in a system-generated audit trail of all GMP-relevant changes and deletions; the reason for a change or deletion of GMP-relevant data is documented; audit trails are available, convertible to an intelligible form and regularly reviewed | configuration + interval + open norm |
| A11 10 | Changes to a system, including its configuration, are made only in a controlled manner under a defined procedure | configuration + process |
| A11 11 | Systems are periodically evaluated to confirm they remain valid and GMP-compliant; where appropriate the evaluation covers functionality, deviation records, incidents, problems, upgrade history, performance, reliability, security and validation status reports. No interval is given | interval + open norm |
| A11 12.1 | Physical and/or logical controls restrict access to authorised persons (examples: keys, pass cards, personal codes with passwords, biometrics, restricted access to equipment and data storage areas) | configuration + open norm |
| A11 12.2 | The extent of security controls depends on the criticality of the system | open norm |
| A11 12.3 | Creation, change and cancellation of access authorisations are recorded | configuration |
| A11 12.4 | Management systems for data and for documents record the identity of operators entering, changing, confirming or deleting data, with date and time | configuration |
| A11 13 | All incidents, not only system failures and data errors, are reported and assessed; the root cause of a critical incident is identified and is the basis for corrective and preventive actions | process |
| A11 14 | Electronic records may be signed electronically (lead-in to 14(a)–(c)) | scope |
| A11 14(a) | Electronic signatures have the same impact as hand-written signatures within the company | process |
| A11 14(b) | Electronic signatures are permanently linked to their record | configuration |
| A11 14(c) | Electronic signatures include the time and date they were applied | configuration |
| A11 15 | When a system is used for batch certification and release, only Qualified Persons can certify release, and the system clearly identifies and records the person releasing or certifying, using an electronic signature | configuration |
| A11 16 | For systems supporting critical processes, provisions (manual or alternative system) ensure continuity after a breakdown; the time to switch is risk-based; the provisions are documented and tested | open norm + process |
| A11 17 | Data may be archived; archived data are checked for accessibility, readability and integrity; after relevant system changes the ability to retrieve archived data is ensured and tested | process |

## 21 CFR Part 11, Subpart B (electronic records)

| Paragraph | Content (summarised) | Type |
|---|---|---|
| P11 11.10 | Closed systems (access controlled by those responsible for the records): procedures and controls ensure authenticity, integrity and, where appropriate, confidentiality of electronic records, and ensure the signer cannot readily repudiate a signed record | scope |
| P11 11.10(a) | Validate systems for accuracy, reliability, consistent intended performance, and the ability to discern invalid or altered records | process + configuration |
| P11 11.10(b) | Ability to generate accurate and complete copies of records in human-readable and electronic form for agency inspection, review and copying | configuration |
| P11 11.10(c) | Protect records so they can be retrieved accurately and readily throughout the retention period | process + configuration |
| P11 11.10(d) | Limit system access to authorised individuals | configuration |
| P11 11.10(e) | Secure, computer-generated, time-stamped audit trails that independently record date and time of operator entries and actions that create, modify or delete records; changes must not obscure previously recorded information; audit trail documentation is retained at least as long as the subject records and is available for agency review and copying | configuration |
| P11 11.10(f) | Operational system checks enforce permitted sequencing of steps and events, as appropriate | open norm |
| P11 11.10(g) | Authority checks ensure only authorised individuals can use the system, sign records, access the operation or input/output device, alter a record, or perform the operation | configuration |
| P11 11.10(h) | Device (for example terminal) checks determine the validity of the source of data input or operational instruction, as appropriate | open norm |
| P11 11.10(i) | Persons who develop, maintain or use the systems have the education, training and experience for their tasks | process |
| P11 11.10(j) | Written policies, adhered to, hold individuals accountable for actions under their electronic signatures, to deter falsification | process |
| P11 11.10(k)(1) | Adequate controls over distribution of, access to and use of documentation for system operation and maintenance | process |
| P11 11.10(k)(2) | Revision and change control procedures for system documentation maintain a time-sequenced audit trail of its development and modification | process |
| P11 11.30 | Open systems: the controls of 11.10 as appropriate plus additional measures such as document encryption and appropriate digital signature standards, to ensure authenticity, integrity and confidentiality from creation to receipt | open norm |

## 21 CFR Part 11, Subpart C (electronic signatures)

| Paragraph | Content (summarised) | Type |
|---|---|---|
| P11 11.50(a)(1) | Signed electronic records show the printed name of the signer | configuration |
| P11 11.50(a)(2) | Signed electronic records show the date and time the signature was executed | configuration |
| P11 11.50(a)(3) | Signed electronic records show the meaning of the signature (for example review, approval, responsibility, authorship) | configuration |
| P11 11.50(b) | These three items are controlled like the electronic record and appear in every human-readable form of it (display, printout) | configuration |
| P11 11.70 | Electronic and handwritten signatures on electronic records are linked to their records so that they cannot be excised, copied or otherwise transferred by ordinary means to falsify a record | configuration + process |
| P11 11.100(a) | Each electronic signature is unique to one individual and is not reused by, or reassigned to, anyone else | configuration |
| P11 11.100(b) | The organisation verifies the identity of the individual before establishing, assigning, certifying or otherwise sanctioning an electronic signature or any of its elements | process |
| P11 11.100(c)(1) | The 11.100(c) lead-in (certification duty) is folded into this row: before or at the time of use, persons certify to FDA that their electronic signatures used on or after 20 August 1997 are intended to be the legally binding equivalent of handwritten signatures. The certification "shall be signed with a traditional handwritten signature and submitted in electronic or paper form"; where to submit is given on FDA's web page on letters of non-repudiation agreement. Quote verified verbatim against source/official/cfr21_11.txt (2026-12-17) | process |
| P11 11.100(c)(2) | On FDA request, persons provide additional certification or testimony that a specific electronic signature is the legally binding equivalent of the handwritten signature | process |
| P11 11.200(a)(1) | Non-biometric signatures use at least two distinct identification components, such as an identification code and a password | configuration |
| P11 11.200(a)(1)(i) | In a series of signings during one continuous period of controlled system access, the first signing uses all components; later signings use at least one component that only the individual can execute and that is designed for that individual only | configuration |
| P11 11.200(a)(1)(ii) | Signings outside one continuous period of controlled system access each use all components | configuration |
| P11 11.200(a)(2) | Non-biometric signatures are used only by their genuine owners | configuration + process |
| P11 11.200(a)(3) | Non-biometric signatures are administered so that use by anyone other than the genuine owner requires the collaboration of two or more individuals | process |
| P11 11.200(b) | Biometric signatures are designed so they cannot be used by anyone other than their genuine owners | process |
| P11 11.300(a) | No two individuals have the same combination of identification code and password | configuration |
| P11 11.300(b) | Identification code and password issuances are periodically checked, recalled or revised (for example password aging) | configuration |
| P11 11.300(c) | Loss management: electronically deauthorise lost, stolen, missing or compromised tokens, cards or other devices, and issue replacements under rigorous controls | process |
| P11 11.300(d) | Transaction safeguards prevent unauthorised use of passwords and identification codes, and detect and report attempts in an immediate and urgent manner to the system security unit and, as appropriate, organisational management | configuration + open norm |
| P11 11.300(e) | Devices bearing or generating identification code or password information (tokens, cards) are tested initially and periodically to ensure they function properly and have not been altered without authorisation | process |
