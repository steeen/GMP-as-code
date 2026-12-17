# Glossary: identifiers used in this project

All identifiers are English. This table lists every input field, decision, outcome and action, so the register, the DMN rules, the Python reference and the test cases use exactly the same names.

## Decisions

| Decision | Requirement |
|---|---|
| `classification` | A1-CLS-01 |
| `qualification` | A1-QUAL-01 |
| `requalification` | A1-REQ-01 |
| `clean_up` | A1-CU-01 |
| `monitoring_particles` | A1-EM-01 |
| `monitoring_viable` | A1-EM-02 |
| `follow_up` | A1-EM-03 |
| `grade_a_series` | A1-EM-04 |

## Input fields and values

| Field | Values / type |
|---|---|
| `grade` | `A`, `B`, `C`, `D` |
| `state` | `at_rest`, `in_operation` |
| `size` | `"0.5"`, `"5.0"` (µm, as strings) |
| `concentration` | integer ≥ 0, particles per m³ |
| `company_limit` | optional integer > 0 (classification, cells with footnote b only) |
| `method` | `air`, `settle_plate`, `contact_plate`, `glove_print` |
| `cfu` | integer ≥ 0 |
| `stricter_action_limit` | optional integer ≥ 0 |
| `alert_level` | optional integer ≥ 0 |
| `last_date` | ISO date `YYYY-MM-DD` of the last (re)qualification |
| `evaluation_date` | ISO date `YYYY-MM-DD` |
| `minutes` | number ≥ 0 |
| `counts` | list of integers ≥ 0 |
| `consecutive_threshold` | optional integer ≥ 2 |
| `outcome` | input of `follow_up`: an outcome of another decision |

## Outputs

| Key | Meaning |
|---|---|
| `outcome` | the outcome of a decision |
| `due_date` | `requalification` only: ISO date or `null` |
| `actions` | `follow_up` only: list of required actions |

## Outcomes

| Outcome | Used by |
|---|---|
| `compliant`, `non_compliant` | classification, qualification |
| `no_limit_ccs` | classification (cells "not specified (a)") |
| `limit_not_set` | classification, monitoring_particles (cells "not predetermined") |
| `within_limits`, `alert_excursion`, `action_excursion` | monitoring_particles, monitoring_viable |
| `no_limit` | monitoring_viable (glove print in grade C and D) |
| `valid`, `expired` | requalification |
| `within_guidance`, `above_guidance` | clean_up |
| `no_signal`, `investigate`, `parameter_missing` | grade_a_series (also `action_excursion`) |
| `invalid_input` | all decisions |

## Actions (follow_up)

| Outcome | Actions, in this fixed order |
|---|---|
| `action_excursion` | `root_cause_investigation`, `batch_impact_assessment`, `capa` |
| `investigate` | `root_cause_investigation` |
| `alert_excursion` | `review_and_follow_up` |
| `limit_not_set` | `set_limit_by_risk_assessment` |
| `within_limits`, `no_signal`, `no_limit` | none |

---

# Branch 2: computerised systems (EU GMP Annex 11 and 21 CFR Part 11)

Identifiers of `register/annex11_part11.yaml`. The full configuration model, the vocabularies and the evaluation order (E1–E4) are in `conventions` of that register; this section lists the names.

## Decisions (branch 2)

| Decision | Requirement |
|---|---|
| `application_validated` | CS-VA-01 |
| `infrastructure_qualification` | CS-VA-02 |
| `manual_entry_check` | CS-DA-02 |
| `backup_schedule` | CS-BK-01 |
| `restore_test` | CS-BK-02 |
| `record_copy_human_readable` | CS-RC-01 |
| `record_copy_electronic` | CS-RC-02 |
| `printout_change_indicator` | CS-RC-03 |
| `audit_trail_enabled` | CS-AT-01 |
| `audit_trail_protected` | CS-AT-02 |
| `audit_trail_settings_restricted` | CS-AT-03 |
| `audit_trail_event_coverage` | CS-AT-04 |
| `audit_trail_field_coverage` | CS-AT-05 |
| `reason_for_change` | CS-AT-06 |
| `audit_trail_retention` | CS-AT-07 |
| `audit_trail_export` | CS-AT-08 |
| `audit_trail_review` | CS-AT-09 |
| `timestamp_origin` | CS-TM-01 |
| `timestamp_time_zone` | CS-TM-02 |
| `clock_synchronisation` | CS-TM-03 |
| `change_control_reference` | CS-CC-01 |
| `periodic_review_due` | CS-PR-01 |
| `authentication_enforced` | CS-AC-01 |
| `access_matches_approval` | CS-AC-02 |
| `shared_accounts` | CS-AC-03 |
| `segregation_of_duties` | CS-AC-04 |
| `access_changes_logged` | CS-AC-05 |
| `inactivity_timeout` | CS-AC-06 |
| `unique_user_ids` | CS-PW-01 |
| `password_age` | CS-PW-02 |
| `password_length` | CS-PW-03 |
| `password_complexity` | CS-PW-04 |
| `account_lockout` | CS-PW-05 |
| `failed_login_recording` | CS-PW-06 |
| `lockout_alert` | CS-PW-07 |
| `credential_review` | CS-PW-10 |
| `signature_name` | CS-ES-01 |
| `signature_date_time` | CS-ES-02 |
| `signature_meaning` | CS-ES-03 |
| `signature_display` | CS-ES-04 |
| `signature_link` | CS-ES-05 |
| `signature_uniqueness` | CS-ES-06 |
| `signature_component_count` | CS-ES-07 |
| `signature_full_authentication` | CS-ES-08 |
| `signature_subsequent_component` | CS-ES-09 |
| `signature_owner_only` | CS-ES-10 |
| `batch_release_qp` | CS-BR-01 |
| `batch_release_signature` | CS-BR-02 |

## Requirement id prefixes (branch 2)

| Prefix | Area |
|---|---|
| `CS-SC` | scope |
| `CS-VA` | validation |
| `CS-RM` | risk management |
| `CS-PE` | personnel |
| `CS-SU` | suppliers and service providers |
| `CS-DA` | data, accuracy checks, data storage |
| `CS-BK` | backup and restore |
| `CS-RC` | record copies and printouts |
| `CS-AT` | audit trail |
| `CS-TM` | time stamps and clock |
| `CS-CC` | change and configuration control |
| `CS-PR` | periodic review (evaluation) |
| `CS-AC` | access control |
| `CS-PW` | identification codes and passwords |
| `CS-IN` | incident management |
| `CS-BC` | business continuity |
| `CS-AR` | archiving |
| `CS-OS` | open systems |
| `CS-DC` | system documentation control |
| `CS-ES` | electronic signatures |
| `CS-BR` | batch release |

## Paragraph ids (branch 2)

| Form | Meaning |
|---|---|
| `A11 P1`–`A11 P3` | the three unnumbered paragraphs of the Annex 11 Principle, numbered in document order |
| `A11 9`, `A11 12.4`, `A11 14(b)` | Annex 11 section or sub-paragraph as printed |
| `P11 11.10`, `P11 11.200(a)(1)(i)` | 21 CFR Part 11 section, lowest numbered level; `P11 11.10` is the introductory text |

## Configuration sections and fields (branch 2)

| Section | Fields |
|---|---|
| `system` | `validation_status` (`validated`, `validation_in_progress`, `not_validated`), `infrastructure_qualified`, `operational_since`, `electronic_signatures_used`, `used_for_batch_certification`, `holds_batch_release_records` |
| `record_types[]` | `name`, `gmp_relevant`, `audit_trail_enabled`, `reason_for_change_required`, `retention_days`, `critical_manual_entry`, `manual_entry_accuracy_check` (`none`, `second_person`, `electronic`) |
| `roles[]` | `role_id`, `permissions` |
| `users[]` | `user_id`, `person_ids`, `shared`, `status` (`active`, `disabled`), `roles`, `qualified_person` |
| `approved_access[]` | `user_id`, `roles` |
| `audit_trail` | `events`, `fields`, `retention_days`, `export_human_readable`, `export_electronic`, `last_review_date` |
| `time` | `timestamp_source` (`system_clock`, `client_clock`, `user_entered`), `timestamps_include_utc_offset`, `clock_synchronised` |
| `security` | `authentication_required`, `anonymous_access_enabled`, `access_change_events_logged`, `account_deletion_possible`, `session_inactivity_timeout_minutes`, `timeout_user_can_disable`, `password_authentication` (`local`, `external`), `password_min_length`, `password_character_classes_required`, `password_max_age_days`, `lockout_threshold`, `failed_logins_logged`, `alert_on_lockout`, `passwords_retrievable` |
| `signatures` | `method` (`non_biometric`, `biometric`), `components`, `first_signing_components`, `subsequent_signing_components`, `non_continuous_signing_components`, `display_fields`, `shown_on_screen`, `shown_on_printout`, `can_be_removed`, `can_be_copied_or_transferred`, `batch_release_requires_signature` |
| `records_export` | `human_readable`, `electronic`, `printout_shows_changes` |
| `backup` | `scheduled`, `interval_hours`, `last_successful_restore_test_date` |
| `periodic_review` | `last_date` |
| `credential_review` | `last_date` (last documented periodic check of issued user ids and passwords; D6a = B) |
| `change_log[]` | `change_id`, `change_control_ref` |
| run input | `evaluation_date` |

## Vocabularies (branch 2)

| Vocabulary | Values |
|---|---|
| `permissions` | `read_record`, `create_record`, `modify_record`, `delete_record`, `approve_record`, `sign`, `release_batch`, `view_audit_trail`, `manage_users`, `manage_roles`, `configure_system`, `disable_audit_trail`, `change_system_time`, `edit_audit_trail`, `delete_audit_trail`, `sign_on_behalf` |
| `gmp_permissions` | `create_record`, `modify_record`, `delete_record`, `approve_record`, `sign`, `release_batch` |
| `admin_permissions` | `manage_users`, `manage_roles`, `configure_system`, `disable_audit_trail`, `change_system_time` |
| `read_only_permissions` | `read_record`, `view_audit_trail` |
| `audit_trail_events` | `create`, `modify`, `delete`, `confirm`, `sign`, `login`, `logout`, `configuration_change` |
| `audit_trail_fields` | `user_id`, `full_name`, `date_time`, `record_id`, `action`, `old_value`, `new_value`, `reason` |
| `access_change_events` | `account_created`, `authorisation_changed`, `account_disabled`, `account_deleted`, `password_reset` |
| `signature_components` | `user_id`, `password`, `pin`, `token`, `smart_card`, `one_time_code`, `biometric` (D5 = B) |
| `owner_only_components` | `password`, `pin`, `biometric` (D5 = B) |
| `signature_display_fields` | `printed_name`, `user_id`, `date`, `time`, `time_zone`, `meaning`, `role` |

## Company parameters (branch 2, no defaults)

| Parameter | Type | Used by |
|---|---|---|
| `max_password_age_days` | integer 1–36500 | CS-PW-02 |
| `min_password_length` | integer 1–1024 | CS-PW-03 |
| `min_password_character_classes` | integer 1–4 | CS-PW-04 |
| `max_failed_login_attempts` | integer 1–1000 | CS-PW-05 |
| `max_inactivity_timeout_minutes` | integer 1–525600 | CS-AC-06 |
| `max_backup_interval_hours` | integer 1–876000 | CS-BK-01 |
| `restore_test_interval_days` | integer 1–36500 | CS-BK-02 |
| `audit_trail_review_interval_days` | integer 1–36500 | CS-AT-09 |
| `periodic_review_interval_days` | integer 1–36500 | CS-PR-01 |
| `credential_review_interval_days` | integer 1–36500 | CS-PW-10, CS-PW-02 (gate 2, D6a) |

## Outputs and outcomes (branch 2)

| Key | Meaning |
|---|---|
| `outcome` | `compliant`, `non_compliant`, `recommendation_not_met`, `not_applicable`, `parameter_missing`, `invalid_input` |
| `findings_mandatory` | sorted list of mandatory findings (user_id, role_id, record type name, change_id, vocabulary value or input path); non-empty exactly when `non_compliant` |
| `findings_recommendation` | sorted list of recommendation findings (severity `recommendation` or `mixed`); non-empty on `recommendation_not_met`, and on `non_compliant` of a mixed requirement that also has a recommendation finding |
| `due_date` | interval requirements (CS-BK-02, CS-AT-09, CS-PR-01, CS-PW-10) only: ISO date, or `null` unless the outcome is `compliant` or `non_compliant` |

## Other register keys (branch 2)

| Key | Meaning |
|---|---|
| `form: interval` | a parameterised open norm checked as a date interval (CS-AT-09, CS-BK-02, CS-PR-01, CS-PW-10); outputs `due_date` |
| evaluation call | export + run input `evaluation_date` + company parameters; the last two are never read from the export (`conventions.evaluation_call`) |
| `applies_if` | conditions `path == value` or `path contains value` (string list), joined by ` and `, evaluated left to right (E1) |
| `gate_decisions` | list of ids in `conventions.decisions` (D1–D5, D6a–D6c, D7–D9, decided by Steven at gate 2, 2026-12-17): informational; implement the rule as written |
| `severity` | `mandatory` (findings give `non_compliant`), `recommendation` (findings give `recommendation_not_met`; not forced by the 2011 texts, D2 = B) or `mixed` (rule labels each finding) |
| date range | `0001-01-01` to `9999-12-31`; a due date beyond it gives `invalid_input` |

## Verification outputs (branch 2)

| Name | Meaning |
|---|---|
| `docs/annex11-verification-report.md` | Generated by `tools/verification_report.py`: per requirement the paragraph, executable or not (with the reason), severity, configuration items read, company parameters, number of cases, expected outcomes, comparison result and gate decisions; the run on the fixtures; the gate 2 and later decisions |
| outcome codes in the report | `C` compliant, `NC` non_compliant, `RNM` recommendation_not_met, `NA` not_applicable, `PM` parameter_missing, `II` invalid_input |
| `traceability_annex11.csv` | Generated by `checks/traceability_annex11.py`, one row per (paragraph, requirement) pair. Columns: `paragraph`, `requirement`, `title`, `type`, `executable`, `severity`, `decision`, `dmn_decisions` (file and decision table names), `reference_function`, `case_count`, `case_ids`, `result`, `gate_decisions`, `implementation_note` |
| variant | `tests/fixtures/annex11/variants/<requirement>.yaml`: a JSON Patch on the compliant system that makes exactly that requirement fail (side effects on other requirements are documented in the file) |
