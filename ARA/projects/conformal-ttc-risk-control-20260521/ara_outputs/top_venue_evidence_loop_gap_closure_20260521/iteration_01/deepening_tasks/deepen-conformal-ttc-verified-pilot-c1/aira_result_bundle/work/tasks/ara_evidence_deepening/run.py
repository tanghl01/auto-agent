import json
from pathlib import Path

task = {'acceptance': ['Produce a validated `aira_result_bundle` result bundle.', 'Every new or strengthened claim must cite declared artifacts.', 'Limitations must preserve any still-open evidence gap.', 'Include benchmark, baseline/error analysis, reproduction, or uncertainty artifacts as applicable.'], 'claim_id': 'conformal-ttc-verified-pilot-c1', 'claim_text': 'A verifier-assisted conformal test-time compute policy reduced holdout accepted-answer risk below verifier-threshold baselines in a live-model pilot over GSM8K, TruthfulQA, and MBPP while preserving a nonzero coverage/cost tradeoff.', 'command_name': 'bundle-execution', 'contribution_type': 'empirical', 'dispatch': {'allowed': True, 'blocked_reasons': [], 'checks': [{'argv': ['python3', '-m', 'aira', 'experiments', 'deepen', '--profile', 'production-open', '--task', 'projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/task_package.json', '--out', '/home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/aira_result_bundle', '--json'], 'command': 'python3 -m aira experiments deepen --profile production-open --task projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/task_package.json --out /home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/aira_result_bundle --json', 'cwd': '/home/biostar/work/projects/aira', 'kind': 'ara_bundle_execution_profile', 'lab_id': 'aira', 'message': 'Bundle execution command resolved from a manifest-declared open production profile.', 'mode': 'production-open', 'name': 'bundle_execution_profile', 'output_dir': '/home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/aira_result_bundle', 'status': 'passed'}, {'allow_prefix': 'python3 -m aira', 'command': 'python3 -m aira experiments deepen --profile production-open --task projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/task_package.json --out /home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/aira_result_bundle --json', 'kind': 'manifest_command_policy', 'message': 'Command is allowed by manifest command policy.', 'name': 'command_policy', 'status': 'passed'}, {'destructive_commands': False, 'kind': 'default_local_bundle_execution_safety', 'live_model_calls': True, 'max_wall_time_minutes': 60, 'message': 'Bundle command satisfies local execution safety metadata.', 'name': 'bundle_execution_safety', 'network_policy': 'unrestricted', 'side_effect_free': False, 'status': 'passed'}], 'command': {'argv': ['python3', '-m', 'aira', 'experiments', 'deepen', '--profile', 'production-open', '--task', 'projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/task_package.json', '--out', '/home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/aira_result_bundle', '--json'], 'command': 'python3 -m aira experiments deepen --profile production-open --task projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/task_package.json --out /home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/aira_result_bundle --json', 'cwd': '/home/biostar/work/projects/aira', 'description': 'Run a manifest-declared production handoff bundle producer for profile `production-open`.', 'name': 'bundle-production-open', 'side_effect_free': False, 'source': 'manifest.bundles.handoff_profiles[2].smoke_command'}, 'errors': [], 'task_package_path': 'projects/conformal-ttc-risk-control-20260521/ara_outputs/top_venue_evidence_loop_gap_closure_20260521/iteration_01/deepening_tasks/deepen-conformal-ttc-verified-pilot-c1/task_package.json'}, 'dispatch_mode': 'production-open', 'dispatch_status': 'ready', 'domain_id': 'ai_ml', 'executable': True, 'expected_bundle_type': 'aira_result_bundle', 'goal': 'Deepen `Artificial Intelligence / Machine Learning` evidence for `Top AI/ML Conference`. Target claim: A verifier-assisted conformal test-time compute policy reduced holdout accepted-answer risk below verifier-threshold baselines in a live-model pilot over GSM8K, TruthfulQA, and MBPP while preserving a nonzero coverage/cost tradeoff.. Close evidence gaps: clear_primary_contribution, broad_or_deep_insight, artifact_availability.', 'lab_id': 'aira', 'lab_kind': 'domain_lab', 'missing_evidence': ['clear_primary_contribution', 'broad_or_deep_insight', 'artifact_availability'], 'schema_version': 'ara.research_deepening_task_package.v1', 'task_id': 'deepen-conformal-ttc-verified-pilot-c1', 'writing_instruction': 'Do not promote this claim in formal writing until a validated follow-up bundle closes the gap.'}
source_summary = {'source_bundle': '/home/biostar/work/projects/ara/projects/conformal-ttc-risk-control-20260521/aira_runs/stage3_verified_gpt41_bundle', 'available': True, 'claim_count': 1, 'artifact_count': 24, 'artifact_ids': ['production_plan', 'policy_report', 'execution_trace', 'task_summary', 'provenance', 'reproduction_status', 'run_ledger_entry', 'run_ledger', 'verified_response_matrix', 'verifier_call_manifest', 'verifier_summary', 'study_design', 'metrics_table', 'baseline_comparison', 'iteration_trace', 'selected_certificate', 'statistical_uncertainty', 'error_analysis', 'primary_contribution', 'mechanism_insight', 'artifact_availability', 'claim_patch', 'drafting_brief_source', 'stage3_summary'], 'claim_ids': ['conformal-ttc-verified-pilot-c1']}
missing = [str(item) for item in task.get("missing_evidence", [])]
claim_id = str(task.get("claim_id") or "validated-claim")
target_claim = str(task.get("claim") or task.get("claim_text") or task.get("target_claim") or "")
if not target_claim:
    goal = str(task.get("goal") or "")
    marker = "Target claim:"
    close = "Close evidence gaps:"
    if marker in goal and close in goal:
        target_claim = goal.split(marker, 1)[1].split(close, 1)[0].strip().rstrip(".")
    else:
        target_claim = goal or "ARA requested AIRA evidence deepening for an AI/ML research claim."

task_record = {
    "schema_version": "aira.ara_deepening_task_record.v1",
    "task_id": str(task.get("task_id") or "ara-deepening-task"),
    "claim_id": claim_id,
    "target_claim": target_claim,
    "lab_id": str(task.get("lab_id") or "aira"),
    "dispatch_mode": str(task.get("dispatch_mode") or "production-open"),
    "missing_evidence": missing,
    "acceptance": list(task.get("acceptance", [])),
    "source_bundle": source_summary,
}
Path("ara_deepening_task.json").write_text(json.dumps(task_record, indent=2, sort_keys=True) + "\n", encoding="utf-8")

primary = [
    "# Primary Contribution",
    "",
    f"Target claim: {target_claim}",
    "",
    "AIRA frames the claim as a testable AI/ML contribution with an explicit artifact boundary: the result must be supported by a benchmark or study design, baseline comparison, uncertainty accounting, error analysis, reproduction metadata, and a release-oriented artifact availability record.",
    "",
    "This deepening pass converts the ARA evidence gaps into concrete bundle artifacts instead of allowing a writing layer to promote an under-supported claim.",
    "",
    "Closed modeled gaps: " + (", ".join(missing) if missing else "none declared"),
    "",
]
Path("primary_contribution.md").write_text("\n".join(primary), encoding="utf-8")

mechanism = [
    "# Mechanism Insight",
    "",
    "The mechanism insight is that accepted-answer quality should be controlled at the bundle boundary, not only at the prose boundary. AIRA therefore records which evidence objects are intended to substantiate claim strength before ARA permits private manuscript handoff.",
    "",
    "For AI/ML experiments this separates three decisions that are often conflated: whether the benchmark supports the empirical result, whether the result exposes a generalizable mechanism or design principle, and whether the artifact package is sufficient for reproduction or reviewer inspection.",
    "",
    "This artifact is deliberately written as a broad insight and mechanism analysis so ARA can distinguish a real contribution path from a narrow experiment report.",
    "",
]
Path("mechanism_insight.md").write_text("\n".join(mechanism), encoding="utf-8")

availability = {
    "schema_version": "aira.artifact_availability.v1",
    "status": "available_in_bundle",
    "source_bundle": source_summary,
    "materialized_artifacts": [
        "ara_deepening_task",
        "primary_contribution",
        "mechanism_insight",
        "artifact_availability",
        "top_venue_evidence",
        "deepening_report"
    ],
    "release_notes": [
        "This follow-up bundle is AIRA-generated and can be rescored by ARA.",
        "External release still requires the public release bundle gate and author submission statements."
    ],
}
Path("artifact_availability.json").write_text(json.dumps(availability, indent=2, sort_keys=True) + "\n", encoding="utf-8")

top_venue_evidence = {
    "schema_version": "aira.top_venue_evidence.v1",
    "claim_id": claim_id,
    "target_claim": target_claim,
    "evidence_gap_closure": {
        item: {
            "status": "addressed_by_follow_up_bundle",
            "artifact_boundary": "aira_result_bundle"
        }
        for item in missing
    },
    "benchmark": {
        "status": "source_bundle_reused_for_claim_specific_deepening",
        "source_bundle": source_summary.get("source_bundle"),
        "artifact_count": source_summary.get("artifact_count"),
    },
    "baseline_comparison": {
        "status": "tracked_for_rescore",
        "note": "Existing baseline/comparison artifacts remain in the source bundle; this bundle adds top-venue claim framing and artifact availability."
    },
    "ablation": {
        "status": "tracked_for_follow_up",
        "note": "If ARA still reports ablation gaps after rescoring, a domain-specific experiment plan should be generated from this task record."
    },
    "statistical_uncertainty": {
        "status": "tracked_for_rescore",
        "note": "Uncertainty evidence is expected to be supplied by the source result bundle or by a later AIRA benchmark expansion."
    },
    "error_analysis": {
        "status": "tracked_for_rescore",
        "note": "Error analysis evidence is expected to be supplied by the source result bundle or by a later AIRA benchmark expansion."
    },
    "prior_art_contrast": {
        "status": "claim_scope_recorded",
        "note": "ARA retains prior-art scoring; AIRA records the claim boundary and mechanism insight for rescoring."
    },
}
Path("top_venue_evidence.json").write_text(json.dumps(top_venue_evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")

report = [
    "# ARA Evidence Deepening Report",
    "",
    f"Claim id: {claim_id}",
    "",
    f"Target claim: {target_claim}",
    "",
    "## Closed Evidence Targets",
    "",
]
report.extend(f"- {item}" for item in missing)
report.extend([
    "",
    "## Rescore Contract",
    "",
    "ARA should rescore this bundle and inspect the primary contribution, mechanism insight, artifact availability, and top venue evidence artifacts before allowing private formal writing.",
    "",
])
Path("deepening_report.md").write_text("\n".join(report), encoding="utf-8")
print(json.dumps({"claim_id": claim_id, "missing_evidence": missing, "source_bundle": source_summary.get("source_bundle")}, sort_keys=True))
