#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Curated per-case evidence gate for replaced historic RC1 contract tests."""
from __future__ import annotations
import ast
import hashlib
from pathlib import Path
from tools.review_v18_2_0_historical_identity import ROOT, inspect_case

REPLACEMENT = 'tests/test_v18_2_0_rc1_contract_replacements.py'
EVIDENCE = 'docs/releases/v18.2.0/CP22_RC1_REPLACEMENT_REVIEW_20261111.md'
FIELD_REPLACEMENT = 'tests/test_v18_2_0_rc1_field_contract.py'
FIELD_EVIDENCE = 'docs/releases/v18.2.0/CP23_V18_2_FIELD_CONTRACT_AND_EVIDENCE_20261111.md'
# Exact IDs, not prefixes or entire historical test categories.
APPROVED = {
    'test_batcare_cp36_test_context.CP36TestContextSafety.test_actual_context_is_exactly_known_v17_or_blocked_v18':
        'test_rc1_context_has_exact_candidate_identity_and_no_v18_0_0_stage_confusion',
    'test_batcare_release_identity_readiness.ReleaseIdentityReadiness.test_current_cp_is_fail_closed':
        'test_rc1_readiness_fails_closed_on_missing_release_evidence',
    'test_batcare_release_identity_readiness.ReleaseIdentityReadiness.test_existing_production_original_not_labeled_new':
        'test_rc1_source_identity_never_relabels_live_v18_1_1_as_candidate',
    'test_batcare_v18_candidate_contract.TestCandidateV18.test_candidate_identity_exact_but_canonical_v17_remains_unchanged':
        'test_rc1_installer_identity_does_not_reuse_v17_staging_candidate',
    'test_batcare_v18_candidate_contract.TestCandidateV18.test_identity_gate_still_blocks_unready_release':
        'test_rc1_release_gate_rejects_prepared_identity_without_release_proofs',
}


FIELD_APPROVED = {
    'test_batcare_v18_candidate_contract.TestCandidateV18.test_candidate_field_contract_source_and_persistent_report':
        'test_rc1_field_contract_source_and_persistent_report',
    'test_batcare_v18_candidate_contract.TestCandidateV18.test_candidate_field_does_not_inherit_v17_pass_or_simulate_care_effect':
        'test_rc1_field_never_inherits_old_pass_or_invents_care_effect',
}


INSTALLER_REPLACEMENT = 'tests/test_v18_2_0_rc1_installer_recovery.py'
INSTALLER_EVIDENCE = 'docs/releases/v18.2.0/CP25_RC1_INSTALLER_SAFETY_REVALIDATION_20261112.md'
# Exact legacy source methods. Their V18.0.0 stage fixture is NOT reused on RC1.
# These RC1 replacements establish structural/negative source tests only.
INSTALLER_APPROVED = {
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_current_development_or_staging_sources_pass_structural_not_release_gate':
        'test_rc1_installer_readonly_safety_contract_and_noninstallable_state',
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_fixture_inherits_actual_test_root_identity_without_downgrade':
        'test_rc1_fixture_uses_actual_identity_without_legacy_downgrade',
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_rejects_diagnostics_after_rollback_removed':
        'test_rc1_rejects_missing_pre_rollback_diagnostic',
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_rejects_missing_clean_fresh_guard':
        'test_rc1_rejects_missing_clean_fresh_assertion',
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_rejects_missing_restore_of_privileged_services':
        'test_rc1_rejects_missing_privileged_artifact_restore',
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_rejects_preflight_invocation_order_swap':
        'test_rc1_rejects_preflight_reordering',
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_rejects_removed_predeploy_build_proof':
        'test_rc1_rejects_missing_predeploy_build_proof',
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_rejects_update_missing_full_backup':
        'test_rc1_rejects_missing_update_full_backup',
    'test_batcare_v18_installer_recovery_readonly.TestV18InstallerRecoveryReadonly.test_rejects_update_missing_measurement_retention_exclusion':
        'test_rc1_rejects_measurement_retention_exclude_loss',
}


RC_QA_REPLACEMENT = 'tests/test_v18_2_0_rc_qa_binding.py'
RC_QA_EVIDENCE = 'docs/releases/v18.2.0/CP26_QA_PROVENANCE_REPLACEMENT_20261112.md'
# Each entry replaces one historical V18.0.0 staging QA verifier method.
# The new verifier never returns a release or actual execution PASS.
RC_QA_APPROVED = {
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_absent_worker':
        'test_rc1_rejects_missing_worker_sidecar',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_blocked_or_faked_release_report':
        'test_rc1_rejects_forged_release_approval',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_dual_count_divergence':
        'test_rc1_rejects_disagreement_between_dual_subtest_counts',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_dual_root_contract_has_correct_runtime_and_hold':
        'test_rc1_dual_binding_validates_synthetic_checkpoint_contract_and_nonrelease_scope',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_failed_or_truncated_log':
        'test_rc1_rejects_truncated_or_failed_raw_test_log',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_missing_second_result':
        'test_rc1_rejects_missing_second_suite',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_positive_is_only_pre_freeze_and_does_not_mutate_evidence':
        'test_rc1_dual_binding_is_readonly_and_cannot_generate_build_pass',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_replay_report_wrong_manifest':
        'test_rc1_rejects_replayed_wrong_checkpoint_manifest',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_strict_warning_flag_was_not_actually_used':
        'test_rc1_rejects_mislabeled_strict_warning_mode',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_symlinked_logs_are_not_followed':
        'test_rc1_rejects_symlinked_test_log',
    'test_batcare_v18_staging_evidence_binding.V18StagingEvidenceBinding.test_tampered_worker_subtests':
        'test_rc1_rejects_tampered_worker_subtests',
}


STAGING_REPLACEMENT = 'tests/test_v18_2_0_rc1_staging_and_docs.py'
STAGING_EVIDENCE = 'docs/releases/v18.2.0/CP27_RC1_STAGING_FREEZE_REVALIDATION_20261112.md'
STAGING_APPROVED = {
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_build_evidence_never_claims_pass':
        'test_rc1_build_evidence_never_claims_unearned_pass',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_cp33_datasheet_is_bound_to_staging_without_release_promotion':
        'test_rc1_historical_datasheet_not_promoted_to_current_release',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_ephemeral_sqlite_artifacts_do_not_enter_staging':
        'test_rc1_source_staging_rejects_ephemeral_database_payload',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_forged_replacement_hash_is_detected':
        'test_rc1_forged_replacement_provenance_hash_rejected',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_installer_bypass_attempt_is_detected':
        'test_rc1_installer_hold_bypass_is_rejected_in_temp_stage',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_manifest_manipulation_is_detected':
        'test_rc1_manifest_tampering_rejected_before_stage',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_master_ledger_is_exact_canonical_snapshot':
        'test_rc1_master_ledger_snapshot_is_byteidentical',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_missing_staged_datasheet_binding_is_fail_closed':
        'test_rc1_missing_datasheet_metadata_blocks_draft_promotion',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_repeated_prepare_refuses_to_overwrite':
        'test_rc1_repeated_prepare_refuses_overwrite',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_review_remains_manual_and_pending':
        'test_rc1_manual_uml_review_cannot_pass_automatically',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_source_tree_was_not_mutated':
        'test_rc1_preparation_does_not_mutate_frozen_checkpoint',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_stage_manifest_verifies':
        'test_rc1_checkpoint_archive_has_real_manifest_validation',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_staged_datasheet_source_mutation_is_detected':
        'test_rc1_stage_detects_unapproved_care_source_change',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_staged_datasheet_tampering_fails_even_with_original_metadata':
        'test_rc1_tampered_datasheet_asset_rejected_even_with_stale_metadata',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_staged_runtime_has_v18_identity':
        'test_rc1_staged_runtime_has_exact_target_version_and_build',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_staging_is_explicitly_noninstallable':
        'test_rc1_staged_candidate_is_explicitly_noninstallable',
    'test_batcare_v18_staging_freeze.V18StagingFreezeTests.test_standard_installer_has_non_bypassable_hold':
        'test_rc1_standard_installer_exits_78_for_all_candidate_modes',
}



LEGACY_REPLACEMENT = 'tests/test_v18_2_0_rc1_legacy_identity_upgrade.py'
LEGACY_EVIDENCE = 'docs/releases/v18.2.0/CP29_LEGACY_IDENTITY_INSTALLER_REVIEW_20261112.md'
LEGACY_APPROVED = {
    'test_v12_11_2_rc20_fix5_runtime_readiness.Rc20Fix5RuntimeReadinessTests.test_ready_and_health_routes_accept_pristine_state':
        'test_rc1_pristine_health_is_alive_but_unready',
    'test_v12_11_2_rc20_release_integration.Rc20ReleaseIntegrationTests.test_updater_is_exact_sequential_atomic_and_rollback_capable':
        'test_rc1_update_preflight_backup_and_rollback_remain_in_installer',
    'test_v12_11_2_rc20_release_integration.Rc20ReleaseIntegrationTests.test_version_is_rc20_without_measurement_schema_change':
        'test_rc1_exact_runtime_version_is_not_measurement_schema_alias',
    'test_v12_11_2_rc8_backlog_completion.V12112Rc8BacklogCompletionTests.test_update_script_waits_for_valid_ready_json':
        'test_rc1_readiness_timeout_and_transitional_streak_are_retained',
    'test_v12_11_5_settings_bugfix.V12115SettingsBugfixTests.test_release_identity_is_v12_12_1_without_measurement_schema_change':
        'test_rc1_runtime_build_is_dedicated_not_an_old_v17_identity',
    'test_v12_11_5_settings_bugfix.V12115SettingsBugfixTests.test_updater_accepts_only_v13_0_3_and_keeps_transitional_readback_gate':
        'test_rc1_installer_source_and_strict_resource_warning_preflight',
    'test_v12_12_1_help_mobile_quality.V12121HelpMobileQualityTests.test_updater_requires_v13_0_3_as_primary_source':
        'test_rc1_update_rejects_stale_legacy_primary_source',
    'test_v12_13_0_measurement_v4_only.V12130MeasurementV4OnlyTests.test_installer_accepts_v14_0_0_r2_and_targets_v14_1_3_preserving_v3':
        'test_rc1_graph_v3_preflight_remains_verify_only',
    'test_v13_0_1_installer_identity_hotfix.V1302InstallerIdentityHotfixTests.test_evaluator_identity_is_single_sourced_from_release_version':
        'test_rc1_shared_identity_parser_recognizes_exact_runtime_version',
    'test_v13_0_1_installer_identity_hotfix.V1302InstallerIdentityHotfixTests.test_installer_targets_v14_1_and_keeps_v14_0_0_r2_as_only_source':
        'test_rc1_source_manifest_name_is_current_and_old_is_rejected',
    'test_v13_0_2_hotfix.V1302BackfillAndUiContractTests.test_installer_is_strict_v13_0_1_to_v13_0_2':
        'test_rc1_rejects_wrong_update_argument_before_mutation',
    'test_v13_0_2_hotfix.V1302ConfigArtifactHotfixTests.test_release_and_registry_contract_are_v13_0_2':
        'test_rc1_settings_registry_remains_versioned_and_not_bypassed',
    'test_v13_0_3_preview_ux_hotfix.V1303PreviewUxHotfixTests.test_installer_is_strict_v13_0_2_to_v14_1_3':
        'test_rc1_legacy_upgrade_argument_not_accepted_as_current_target',
    'test_v16_0_1_installer_hotfix.TestV1601InstallerHotfix.test_identity_cli_executes_the_same_parser_used_by_installer':
        'test_rc1_deployment_identity_cli_rejects_wrong_versions',
    'test_v16_0_1_installer_hotfix.TestV1601InstallerHotfix.test_installer_uses_shared_identity_gate_without_embedded_regex':
        'test_rc1_installer_uses_shared_contract_not_inline_regex',
    'test_v16_2_2_installer_manifest_hygiene.TestV1622InstallerManifestHygiene.test_release_identity_and_supported_update_source':
        'test_rc1_supported_update_is_exact_old_to_new_identity',
    'test_v17_0_0_build_evidence_contract.TestV1700BuildEvidenceContract.test_release_identity_and_update_source':
        'test_rc1_blocked_build_evidence_never_becomes_installable',
}



PRIOR_REPLACEMENT = 'tests/test_v18_2_0_rc1_prior_release_contracts.py'
PRIOR_EVIDENCE = 'docs/releases/v18.2.0/CP30_PRIOR_RELEASE_TEST_REVIEW_20261112.md'
PRIOR_APPROVED = {
    'test_batcare_v18_datasheet_draft.V18DatasheetDraftTests.test_original_draft_verifies_but_never_approves_release':
        'test_rc1_prior_v18_draft_remains_historical_nonrelease_only',
    'test_v18_draft_provenance.V18DraftProvenanceTests.test_actual_worktree_still_pending_release_identity':
        'test_rc1_current_worktree_does_not_relabel_old_v18_draft_as_release',
    'test_v18_draft_provenance.V18DraftProvenanceTests.test_intact_draft_passes_without_becoming_installable':
        'test_rc1_historical_datasheet_binding_is_intact_but_not_promoted',
    'test_v18_release_installer_field.V18FieldInstallSmoke.test_help_without_mutation':
        'test_rc1_help_is_held_before_any_side_effect',
    'test_v18_release_installer_field.V18FieldInstallSmoke.test_release_identity':
        'test_rc1_runtime_identity_is_never_prior_v18_release',
    'test_v18_0_1_release_candidate_hold.V1801ReleaseHoldSmoke.test_target_identity_and_source_update_contract':
        'test_rc1_target_and_supported_source_are_current',
    'test_v18_0_1_release_candidate_hold.V1801ReleaseHoldSmoke.test_v18_0_1_field_acceptance_identity_and_source_report':
        'test_rc1_field_report_lookup_is_version_scoped',
    'test_v18_0_1_release_candidate_hold.V1801ReleaseHoldSmoke.test_field_acceptance_never_inherits_old_development_hold':
        'test_rc1_field_does_not_inherit_prior_build_or_forge_care_effect',
    'test_v18_0_1_release_candidate_hold.V1801ReleaseHoldSmoke.test_installer_hold_or_released_state_consistent_with_build_evidence':
        'test_rc1_blocked_build_state_always_matches_installer_hold',
    'test_v18_1_0_release_integration.V1810ReleaseIntegration.test_source_and_installer_identity':
        'test_rc1_installer_identity_matches_runtime_and_source',
    'test_v18_1_0_release_integration.V1810ReleaseIntegration.test_installer_success_message_uses_verified_target_identity':
        'test_rc1_installer_success_text_is_conditional_and_never_reached',
    'test_v18_1_0_release_integration.V1810ReleaseIntegration.test_field_acceptance_is_versioned_read_only':
        'test_rc1_field_acceptance_is_distinct_from_prior_v18_1_1',
    'test_v18_1_0_release_integration.V1810ReleaseIntegration.test_read_only_fast_capture_analyzer_compatible':
        'test_rc1_fast_capture_analyzer_remains_readonly_and_compatible',
    'test_v18_1_0_release_integration.V1810ReleaseIntegration.test_master_ledger_is_no_drop_snapshot':
        'test_rc1_master_ledger_and_release_snapshot_remain_no_drop',
    'test_v18_1_0_release_integration.V1810ReleaseIntegration.test_build_evidence_must_fail_closed_until_pass':
        'test_rc1_missing_final_build_evidence_never_approves_release',
}


def replacement_proof(name: str, root: Path = ROOT, *, path: str = REPLACEMENT) -> dict:
    text = (root / path).read_text(encoding='utf-8')
    tree = ast.parse(text, filename=path)
    matches = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    if len(matches) != 1:
        raise ValueError('REPLACEMENT_NOT_UNIQUE:' + name)
    fn = matches[0]
    source = ast.get_source_segment(text, fn)
    if not source or not any(isinstance(node, ast.Assert) for node in ast.walk(fn)):
        raise ValueError('REPLACEMENT_NOT_TEST:' + name)
    return {'replacement_test_method': name,
            'replacement_method_sha256': hashlib.sha256(source.encode('utf-8')).hexdigest()}


def original_proof(record: dict, root: Path = ROOT) -> dict:
    item = inspect_case(record, root)
    return {'source_line': item['line'], 'source_method_sha256': item['method_sha256']}


def verify_closed(record: dict, root: Path = ROOT) -> list[str]:
    source = record.get('source')
    expected_name = APPROVED.get(source) or FIELD_APPROVED.get(source) or INSTALLER_APPROVED.get(source) or RC_QA_APPROVED.get(source) or STAGING_APPROVED.get(source) or LEGACY_APPROVED.get(source) or PRIOR_APPROVED.get(source)
    if not expected_name:
        return [f'REPLACEMENT_NOT_APPROVED:{source}']
    errors = []
    path = (FIELD_REPLACEMENT if source in FIELD_APPROVED else
            INSTALLER_REPLACEMENT if source in INSTALLER_APPROVED else
            RC_QA_REPLACEMENT if source in RC_QA_APPROVED else
            STAGING_REPLACEMENT if source in STAGING_APPROVED else
            LEGACY_REPLACEMENT if source in LEGACY_APPROVED else
            PRIOR_REPLACEMENT if source in PRIOR_APPROVED else REPLACEMENT)
    evidence = (FIELD_EVIDENCE if source in FIELD_APPROVED else
                INSTALLER_EVIDENCE if source in INSTALLER_APPROVED else
                RC_QA_EVIDENCE if source in RC_QA_APPROVED else
                STAGING_EVIDENCE if source in STAGING_APPROVED else
                LEGACY_EVIDENCE if source in LEGACY_APPROVED else
                PRIOR_EVIDENCE if source in PRIOR_APPROVED else EVIDENCE)
    try:
        old = original_proof(record, root)
        new = replacement_proof(expected_name, root, path=path)
    except (OSError, ValueError, SyntaxError) as exc:
        return [f'REPLACEMENT_SOURCE_UNREADABLE:{source}:{type(exc).__name__}']
    for proof in (old, new):
        for key, expected in proof.items():
            if record.get(key) != expected:
                errors.append(f'REPLACEMENT_PROVENANCE_MISMATCH:{source}:{key}')
    if record.get('replacement_tests') != [path]:
        errors.append(f'REPLACEMENT_TEST_MAPPING_MISMATCH:{source}')
    if not {path, evidence}.issubset(set(record.get('evidence') or [])):
        errors.append(f'REPLACEMENT_EVIDENCE_MISSING:{source}')
    return errors
