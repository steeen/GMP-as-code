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
| `docs/annex11-verification-report.md` | Generated by `tools/verification_report.py --branch 2`: per requirement the paragraph, executable or not (with the reason), severity, configuration items read, company parameters, number of cases, expected outcomes, comparison result and gate decisions; the run on the fixtures; the gate 2 and later decisions |
| `docs/ambiguities.md` | Generated by `tools/build_ambiguities.py` from all three registers, the source extracts and the implementations: per branch the open and taken gate decisions, cross-cutting interpretations (IC-nn), company methods (CM-n), open norms and company parameters, each with its paragraph text (marked not verified verbatim) and the DMN decision and reference function that implement it ("not yet implemented" where an implementation does not exist) |
| outcome codes in the report | `C` compliant, `NC` non_compliant, `RNM` recommendation_not_met, `NA` not_applicable, `PM` parameter_missing, `II` invalid_input |
| `traceability_annex11.csv` | Generated by `checks/traceability_annex11.py`, one row per (paragraph, requirement) pair. Columns: `paragraph`, `requirement`, `title`, `type`, `executable`, `severity`, `decision`, `dmn_decisions` (file and decision table names), `reference_function`, `case_count`, `case_ids`, `result`, `gate_decisions`, `implementation_note` |
| variant | `tests/fixtures/annex11/variants/<requirement>.yaml`: a JSON Patch on the compliant system that makes exactly that requirement fail (side effects on other requirements are documented in the file) |

---

# Branch 3: qualification and validation (EU GMP Annex 15, 21 CFR 211, FDA process validation, EMA HBEL)

Identifiers of `register/annex15.yaml` (v0.4.3, approved at gate 2 on 2026-12-17; D29–D31 decided after N3, D33–D35 on 2026-12-18, D32 open). The full export model, vocabularies, arithmetic (R1–R5), validation (V1–V17), evaluation order (E1–E4), differences from branch 2 and deliberate non-checks are in `conventions` of that register; this section lists the names.

## Decisions (branch 3)

| Decision | Requirement |
|---|---|
| `qualification_sequence` | A15-QS-01 |
| `protocol_before_execution` | A15-QS-02 |
| `stage_deviations_resolved` | A15-QS-03 |
| `qualified_before_use` | A15-QS-04 |
| `no_open_critical_deviation` | A15-QS-05 |
| `instruments_in_calibration` | A15-QS-06 |
| `requalification_due` | A15-RQ-01 |
| `validated_before_release` | A15-PV-01 |
| `validation_items_qualified` | A15-PV-02 |
| `validation_protocol_before_start` | A15-PV-03 |
| `cpv_plan_approved` | A15-OV-01 |
| `cpv_review_due` | A15-OV-02 |
| `cleaning_procedure_validated` | A15-CL-01 |
| `dirty_hold_time` | A15-CL-02 |
| `clean_hold_time` | A15-CL-03 |
| `campaign_length` | A15-CL-04 |
| `cleaning_validation_runs` | A15-CL-05 |
| `sampling_recovery` | A15-CL-06 |
| `cleaning_limit_calculation` | A15-CM-01 |
| `residue_within_limit` | A15-CM-02 |
| `limit_matrix_complete` | A15-CM-03 |
| `change_assessed_before_implementation` | A15-CC-01 |
| `change_approved_before_implementation` | A15-CC-02 |
| `revalidation_before_release` | A15-CC-03 |
| `cleaning_revalidation_after_change` | A15-CC-04 |
| `requalification_before_use_after_change` | A15-CC-08 |
| `quality_unit_approval_of_procedure_change` | A15-CC-09 |

## Requirement id prefixes (branch 3)

| Prefix | Area |
|---|---|
| `A15-SC` | scope and definitions |
| `A15-OP` | organising and planning (A15 1) |
| `A15-DO` | documentation (A15 2) |
| `A15-QS` | qualification stages (A15 3) |
| `A15-RQ` | requalification (A15 4) |
| `A15-PV` | process validation (A15 5, FDA PV stages 1–2) |
| `A15-OV` | ongoing / continued process verification (A15 5.28–5.32, FDA PV stage 3) |
| `A15-TR` | transport verification (A15 6) |
| `A15-PK` | packaging validation (A15 7) |
| `A15-UT` | utilities (A15 8) |
| `A15-TM` | test methods (A15 9) |
| `A15-CL` | cleaning validation (A15 10, 211.67) |
| `A15-CM` | cleaning limits (A15 10.6, EMA HBEL) |
| `A15-CC` | change control (A15 11, 211.100(a)) |
| `A15-EQ` | equipment and procedures (21 CFR 211.63–211.68, 211.100(a)) |

## Paragraph ids (branch 3)

| Form | Meaning |
|---|---|
| `A15 P`, `A15 G` | Annex 15 Principle and the "General" paragraph |
| `A15 3.10`, `A15 5.2.1`, `A15 10.6.1` | Annex 15 paragraph as printed (roman sub-items folded in) |
| `A15 GL-<term>` | term of the Annex 15 glossary (section 12), for example `A15 GL-worst-case` |
| `P211 211.63`, `P211 211.67(b)(1)` | 21 CFR 211, lowest numbered level; `P211 211.67(b)` is the lead-in |
| `FDA-PV IV.C.2` | section of the FDA guidance "Process Validation: General Principles and Practices" (2011) |
| `HBEL 4.1`, `HBEL ES` | section of the EMA HBEL guideline (2014); ES = executive summary |
| `HBEL-QA Q6` | question of the EMA Q&A on HBELs (2018) |

## Export sections and fields (branch 3)

| Section | Fields |
|---|---|
| `items[]` | `item_id`, `item_class`, `gmp_use_since`, `pq_required`, `pq_with_process_validation`, `last_requalification_date`, `stages` |
| `items[].stages[]` | `stage_id`, `cycle_id`, `cycle_type`, `superseded`, `covers`, `protocol_approved_date`, `execution_start_date`, `execution_end_date`, `report_approved_date`, `conditional_release_date`, `instrument_ids` |
| `instruments[]` | `instrument_id`, `calibrations` (`calibrated_on`, `valid_until`, `as_found_result`, `as_left_result`, `impact_assessed`) |
| `deviations[]` | `deviation_id`, `object_type`, `object_id`, `stage_id`, `classification`, `status`, `closed_date`, `justified_in_report` |
| `processes[]` | `process_id`, `validation_approach`, `item_ids`, `validation_protocol_approved_date`, `validation_start_date`, `validation_report_approved_date`, `concurrent_validation_approved_date`, `commercial_since`, `cpv_plan_approved_date`, `last_cpv_review_date` |
| `batches[]` | `batch_id`, `process_id`, `manufactured_on`, `released_on`, `ppq_batch` |
| `changes[]` | `change_id`, `procedure_change`, `assessment_date`, `change_approval_date`, `quality_unit_approval_date`, `implementation_date`, `impacts` |
| `changes[].impacts[]` | `object_type`, `object_id`, `revalidation_required`, `revalidation_approved_date`, `concurrent_validation_approved_date` |
| `products[]` | `product_id`, `hbel_basis`, `pde_mg_per_day`, `min_batch_size_kg`, `max_daily_dose_mg` |
| `cleaning_procedures[]` | `procedure_id`, `validated_products`, `validated_item_ids`, `validation_report_approved_date`, `validation_runs_passed`, `validated_max_dirty_hold_minutes`, `validated_max_clean_hold_minutes`, `validated_max_campaign_batches` |
| `cleaning_events[]` | `event_id`, `procedure_id`, `item_id`, `previous_product`, `cleaned_on`, `validation_run`, `cleaning_verified`, `dirty_hold_minutes`, `clean_hold_minutes`, `clean_hold_ended_by`, `campaign_batches` |
| `equipment_trains[]` | `train_id`, `products` |
| `cleaning_limits[]` | `limit_id`, `train_id`, `previous_product`, `next_product`, `shared_surface_area_cm2`, `recorded_limit_ug_per_cm2` |
| `residue_results[]` | `result_id`, `limit_id`, `sample_type`, `sampled_area_cm2`, `rinse_volume_ml`, `below_loq`, `measured`, `loq`, `recovery_percent` |
| run input | `evaluation_date` |

## Vocabularies and derived terms (branch 3)

| Name | Values / meaning |
|---|---|
| `qualification_levels` | `iq`, `oq`, `pq` (order 1, 2, 3) |
| `cycle_types` | `initial`, `requalification`, `post_change` |
| `object_types` | `item`, `process`, `cleaning_procedure` |
| `deviation_classifications` | `critical`, `major`, `minor` |
| `deviation_statuses` | `open`, `closed` |
| `calibration_results` | `pass`, `fail` |
| `validation_approaches` | `traditional`, `continuous`, `hybrid` |
| `hbel_bases` | `pde`, `inactivation_justified` |
| `sample_types` | `swab`, `rinse` |
| `clean_hold_ends` | `use`, `reclean` |
| `limit_sources` | `calculated`, `recorded` |
| `final_level` | `pq` if `pq_required`, otherwise `oq` |
| `pv_level` | `oq` if PQ is done with process validation, otherwise `final_level` |
| `active_stage`, `initial_cycle` | stage not superseded; active stages with `cycle_type == initial` |
| `release_date` | of a stage: earlier non-null of report approval and conditional release |
| `qualified_on(item, d, L)` | every level up to `L` covered in the initial cycle, and every such stage's report approved on or before `d` |
| `in_gmp_use` | `gmp_use_since` not null and on or before `evaluation_date` |
| `first_commercial_release` | of an item: earliest `released_on` of batches of processes that use it |
| partial cycle | a requalification or post-change cycle that does not repeat every lower level (D20) |
| `implemented` | change with `implementation_date` not null and on or before `evaluation_date` |
| `routine_event` | cleaning event with `validation_run == false` |
| id string | non-empty string without `/` (V14) |
| decimal | JSON string, at most 9 + 6 digits, no exponent (V11) |

## Company parameters (branch 3, no defaults)

| Parameter | Type | Used by |
|---|---|---|
| `requalification_interval_days_by_class` | mapping item_class → integer 1–36500 | A15-RQ-01 |
| `cpv_review_interval_days` | integer 1–36500 | A15-OV-02 |
| `min_cleaning_validation_runs` | integer 1–100 | A15-CL-05 |
| `min_recovery_percent` | integer 1–100 | A15-CL-06 |

## Outputs and other register keys (branch 3)

| Key | Meaning |
|---|---|
| `outcome`, `findings_mandatory`, `findings_recommendation` | as branch 2; compound findings join ids with `/` |
| finding suffixes | A15-CM-02: `/no_limit`, `/exceeds`, `/loq` |
| `due_dates` | form `interval` (A15-RQ-01, A15-OV-02): list of `{id, due_date}`, empty unless compliant or non_compliant |
| `calculated_limits` | A15-CM-01: list of `{limit_id, maco_mg, limit_ug_per_cm2}` as decimal strings (R3) |
| `evaluated_results` | A15-CM-02: list of `{result_id, sample_limit, corrected, limit_source}` (R3, R5) |
| `form: company_method` | a calculation whose formula is a company method (CM-1), not regulation (D12) |
| `company_methods.CM-1` | formulas F1–F7: MACO, limit per cm², applied limit, swab limit, rinse limit, recovery correction, corrected LOQ |
| `round_down_3sf`, `round_up_3sf` | rounding toward zero / away from zero to 3 significant figures (R2, R5; R5 display only) |
| `differences_from_branch_2`, `not_checked` | B1–B7 deliberate differences; N1–N11 deliberate non-checks (N1–N8 gate question G3; N9–N11 added 2026-12-18) |
| `gate_decisions` | ids D1–D35 in `conventions.decisions`: D1–D28 decided at gate 2, D29–D31 after N3 (2026-12-17), D33–D35 on 2026-12-18, D32 open (`status: open`, `recommendation`, `current`) |
| types | executable: `status_check`, `open_norm_parameterised`, `calculation_check`; not executable: `scope`, `definition`, `process_requirement`, `open_norm` |

## Verification outputs (branch 3)

| Name | Meaning |
|---|---|
| `docs/annex15-verification-report.md` | Generated by `tools/verification_report.py --branch 3` (code in `tools/verification_report_annex15.py`): per requirement the paragraph, severity, form, export items read, company parameters, cases, expected outcomes, comparison result and gate decisions; the non-executable requirements with their reasons; the run on the fixtures; the cleaning limit worked example; decisions D1–D35, open decisions (D32); interpretations IC-01–IC-14; non-checks N1–N11; each cited paragraph with its strength; limits |
| cleaning limit worked example | Limit L-BA and swab result R-01 of SITE-DEMO, computed by the report generator with exact fractions from CM-1 (F1–F7) and compared with both implementations; a difference makes the report fail |
| `OPEN_OUTSIDE_REGISTER` | Constant in `tools/verification_report_annex15.py` for open items not yet in the register (empty since D33 was recorded in v0.4.3); the generator fails if the register records an id still listed there |
| strength | Extract column (branch 3; branches 1 and 2 since the prose retrofit, 2026-12-23): the force of the official wording, one of `must`, `should`, `may`, `recommendation` (FDA guidance "should"), `statement`, `definition`; for branches 1 and 2 (`must`, `should`, `may`, `statement` only) derived from the modal words of the official paragraph by `strength_of` in `checks/check_extracts_official.py`, which fails on any cell that differs; shown in brackets next to cited paragraphs in the verification report, the explanation and `docs/ambiguities.md` |
| `traceability_annex15.csv` | Generated by `checks/traceability_annex15.py`, one row per (paragraph, requirement) pair. Columns as `traceability_annex11.csv` plus `form`; `dmn_decisions` of a company_method requirement also lists the shared `CM-1 ...` decisions |
| SITE-DEMO | The fictitious site of `tests/fixtures/annex15/compliant_site.yaml` |
