# Watch item: draft revised Annex 11 (2025) mapped to Annex 11 (2011)

> **Draft, not in force.** The draft was published for stakeholder consultation from 7 July 2025 to 7 October 2025. As of 2026-12-17 the [EudraLex Volume 4 page](https://health.ec.europa.eu/medicinal-products/eudralex/eudralex-volume-4_en) still lists Annex 11 "revision January 2011" as the version in force. Nothing in this file is turned into a rule. The register (`register/annex11_part11.yaml`) implements the 2011 text and Part 11 only.

Source: [consultation page](https://health.ec.europa.eu/consultations/stakeholders-consultation-eudralex-volume-4-good-manufacturing-practice-guidelines-chapter-4-annex_en), [draft Annex 11 PDF](https://health.ec.europa.eu/document/download/40231f18-e564-4043-94de-c031f813d38b_en?filename=mp_vol4_chap4_annex11_consultation_guideline_en.pdf). Accessed through web access, which returns paraphrases only. Paragraph numbers and summaries still have to be checked against the PDF before they are relied on.

Structure of the draft: 1 Scope · 2 Principles (2.1–2.8) · 3 Pharmaceutical quality system (3.1) · 4 Risk management (4.1–4.5) · 5 Personnel and training (5.1–5.2) · 6 System requirements (6.1–6.6) · 7 Supplier and service management (7.1–7.5) · 8 Alarms (8.1–8.7) · 9 Qualification and validation (9.1–9.9) · 10 Handling of data (10.1–10.4) · 11 Identity and access management (11.1–11.11) · 12 Audit trails (12.1–12.10) · 13 Electronic signatures (13.1–13.9) · 14 Periodic reviews (14.1–14.3) · 15 Security (15.1–15.20) · 16 Backup (16.1–16.6) · 17 Archiving (17.1–17.5) · Glossary.

## Mapping per 2011 section

| Annex 11 (2011) | Draft 2025 (draft, not in force) | Main changes in the draft | Register ids that would change |
|---|---|---|---|
| Principle (P1–P3) | 1, 2.1, 2.8 | Explicitly "validated before use and kept validated"; ALCOA+ named (2.4); alternative practices allowed if they give equal control (2.3); outsourcing does not transfer responsibility (2.6) | CS-SC-01, CS-VA-01, CS-VA-03 |
| 1 Risk management | 2.2, 4.1–4.5 | Quality risk management to an established procedure (ICH Q9(R1) as an example); data criticality, vulnerability and detectability assessed explicitly | CS-RM-01 |
| 2 Personnel | 5.1–5.2 | QA and vendors added to the cooperating parties; system-specific training matching privileges | CS-PE-01, CS-PE-02 |
| 3 Suppliers (3.1–3.4) | 7.1–7.5 | SLAs and KPIs; contract content listed, including an exit strategy for data and testing of new versions before release | CS-SU-01 to CS-SU-04 |
| 4.1, 4.2, 4.5–4.7 Validation | 9.1–9.9 | Annex 15 principles; installation and patch verification before testing; tests must trace to requirements (untraceable tests do not count); key functions to test listed; conditional approval only with documented risk assessment | CS-VA-04, CS-VA-05, CS-VA-08 to CS-VA-10 |
| 4.3 Inventory and description | none found | The paraphrase found no explicit inventory requirement; configuration recorded in a controlled specification (6.6). **Verify in the PDF** | CS-VA-06 |
| 4.4 User requirements | 2.5, 6.1–6.6 | Full section on system requirements; vendor requirements allowed if the user reviews and owns them; traceability to design and test cases | CS-VA-07 |
| 4.8 Data migration | 10.3, 17.2 | Validated migration process; integrity verified (for example checksum) before source data are deleted | CS-VA-11 |
| 5 Data | 10.2 | Validated interfaces preferred over manual transcription | CS-DA-01 |
| 6 Accuracy checks | 10.1 | Plausibility checks with alerts for manually entered critical data | CS-DA-02 |
| 7.1 Data storage | 10.4, 15, 17.1 | Encryption of critical data where applicable; data centre and security requirements | CS-DA-03 |
| 7.2 Backup | 16.1–16.6 | Backup of data and metadata; risk-based frequency and retention; physical and logical separation; restore tests during validation and after changes to the backup or restore process (no periodic interval stated) | CS-BK-01 to CS-BK-03 |
| 8.1 Printouts | 12.9, 13.6, 17.5 | No general printout requirement found; instead a complete electronic copy that is not flat or locked, searchable and sortable | CS-RC-01, CS-RC-02, CS-AT-08 |
| 8.2 Change indicator on printouts | 13.8, 13.9 | Changes to a signed record must show it as unsigned; hybrid signatures protected by hash code | CS-RC-03 |
| 9 Audit trails | 12.1–12.10 | No longer "consider, based on risk": all manual user interactions are logged (12.1); who, what (old and new value), when (with time zone), why (prompted reason) (12.2); always on and locked; changes to audit trail settings and system time logged and only by an administrator not involved in GMP activities (12.3); searchable (12.4); documented, risk-based, independent review (12.5–12.7); review before batch release unless justified (12.8); available to the QP (12.10) | CS-AT-01 to CS-AT-09, CS-TM-02 |
| 10 Change and configuration management | 3.1(ii), 14.2 | Change control moved to the pharmaceutical quality system; re-validation for significant changes | CS-CC-01 |
| 11 Periodic evaluation | 14.1–14.3 | Content list extended (access and audit trail reviews, vendor KPIs, backup and restore, data integrity, regulatory changes); frequency justified by risk; final review at retirement | CS-PR-01, CS-PR-02 |
| 12.1–12.4 Security | 11.1–11.11, 15.1–15.20 | Shared accounts only if strictly read-only (11.1); first-login password change (11.4); password rules for critical systems (11.5); MFA for remote access from outside controlled perimeters (11.6); lockout after failed attempts, unlock only by an administrator (11.7); mandatory inactivity logout that users cannot disable (11.8); access log per login (11.9); segregation of duties and least privilege (11.10); recurrent access reviews (11.11); information security management, network segmentation, patching, USB control, penetration tests (15) | CS-AC-01 to CS-AC-07, CS-PW-01 to CS-PW-07 |
| 13 Incident management | 3.1(i), 7.5, 14.2 | No separate section; deviations and CAPA under the quality system; incidents and security events in periodic review | CS-IN-01 |
| 14 Electronic signature | 13.1–13.9 | Full re-authentication at signing; consecutive signatures may use password or biometrics only; PIN, smart card or existing session alone not acceptable (13.3); date, time and time zone logged (13.4); prompt for meaning (13.5); display of full name, username, role, meaning, date, time and time zone (13.6); signed records cannot be changed without showing them as unsigned (13.8) | CS-ES-01 to CS-ES-10 |
| 15 Batch release | 12.8, 12.10 | No separate batch release section found; audit trail review before batch release and available to the QP. **Verify in the PDF** | CS-BR-01, CS-BR-02 |
| 16 Business continuity | 15.5–15.7, 16 | Disaster recovery plan with a recovery time objective, tested; replication of critical data to a distant secondary site | CS-BC-01 |
| 17 Archiving | 17.1–17.5 | Read-only status or validated archive; checksum verification; archive backed up like live data; durable media; searchable or exportable | CS-AR-01 |
| (new) | 3 Pharmaceutical quality system | Quality system for computerised systems: deviations, CAPA, change control, internal audits, management review | none |
| (new) | 8 Alarms | Alarm limits justified and changed only by authorised users; critical alarm acknowledgement with comment; alarm log automatic, not editable; periodic review | none |
| (related) | Annex 22 (draft, AI) | Out of scope of this branch | none |

## What this means for the register

- Several interpretation choices in the 2011-based register (shared read-only accounts, segregation of administrator and GMP rights, time zone in time stamps, prompted reason for change, mandatory inactivity time-out) correspond to explicit requirements in the draft. If the draft becomes final with these paragraphs, the `interpretation` field of these requirements becomes a direct source citation.
- The draft adds requirements for which the configuration model has no input yet (MFA for remote access, first-login password change, access log per login, unlock only by an administrator, alarm logs). These would be new requirements, not changes to existing ones.
- Per `graphs/branch-2-annex11-part11.md`: if the final text is published during this branch, the project manager pauses and brings a scope change to Steven.
