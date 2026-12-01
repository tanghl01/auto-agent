"""Command-line entrypoint for the ARA pipeline."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Sequence

import yaml

from ara.api_providers import API_PROVIDERS, configure_api_model, provider_catalog
from ara.catalog import (
    apply_harness_status_reconciliation,
    build_harness_status_audit,
    build_project_status_catalog,
    write_project_status_catalog,
)
from ara.claim_evidence_scoring import score_claim_evidence, write_claim_evidence_score_artifacts
from ara.config import load_config
from ara.contribution_model import build_contribution_model, write_contribution_model_artifacts
from ara.dashboard import (
    build_unified_dashboard,
    render_unified_dashboard_markdown,
    write_unified_dashboard_markdown,
)
from ara.labs.bundle_ingest import validate_result_bundle
from ara.labs.dispatcher import dispatch_lab_command
from ara.labs.legacy_projects import inspect_legacy_project, legacy_project_summary, list_legacy_projects
from ara.labs.legacy_sidecar import export_legacy_sidecar
from ara.labs.onboarding import build_onboarding_plan
from ara.labs.registry import LabRegistry
from ara.labs.smoke import run_domain_smoke_contracts
from ara.literature.memory import default_literature_memory_path
from ara.literature.novelty import assess_idea_text, extract_idea_topic, write_novelty_assessment
from ara.literature.scout import build_literature_report, write_literature_artifacts
from ara.migration import build_rename_compatibility_report
from ara.math_manuscript_pipeline import build_math_manuscript_from_result_bundle
from ara.orchestrator import Orchestrator, resolve_project_name, validate_pipeline_request
from ara.pipeline_contract import bundle_backed_pipeline_enabled, evaluate_bundle_backed_pipeline_contract
from ara.private_manuscript_handoff import build_private_manuscript_handoff
from ara.release.bundle import build_release_bundle, validate_release_bundle
from ara.release.status import evaluate_project_completion_status, evaluate_release_completion_status
from ara.reproduction.bundle import validate_reproduction_bundle
from ara.reproduction.checker import run_reproduction_check
from ara.drafting.context import build_claim_backed_drafting_context
from ara.research_deepening import build_research_deepening_plan, write_research_deepening_plan_artifacts
from ara.top_venue_improvement_loop import run_top_venue_improvement_loop
from ara.top_venue_profiles import (
    build_top_venue_profile_catalog,
    export_top_venue_profiles,
    validate_top_venue_profile_catalog,
)


SUBCOMMANDS = {
    "labs",
    "bundles",
    "reproduce",
    "release",
    "literature",
    "ideas",
    "legacy",
    "pipeline",
    "drafting",
    "manuscript",
    "catalog",
    "dashboard",
    "projects",
    "migration",
    "top-venue",
}


def build_parser() -> argparse.ArgumentParser:
    """Parser for the main ARA serial research pipeline."""
    parser = argparse.ArgumentParser(description="Run the ARA research pipeline.")
    parser.add_argument("topic_arg", nargs="?", help="Research topic/question. Optional when resuming an existing project.")
    parser.add_argument("--topic", dest="topic_flag", help="Research topic/question.")
    parser.add_argument("--name", "--project-name", dest="project_name", help="Project directory name.")
    parser.add_argument("--start-from", choices=Orchestrator.STAGES, default="ideation", help="Stage to start from.")
    parser.add_argument("--stop-after", choices=Orchestrator.STAGES, help="Stage to stop after.")
    parser.add_argument("--resume-run", help="Resume a prior run ID using its verified stage checkpoints.")
    parser.add_argument("--run-id", help="Assign an ID to this execution for checkpoint tracking.")
    parser.add_argument("--config", dest="config_path", help="Path to config YAML. Defaults to config.yaml.")
    parser.add_argument("--output-dir", type=Path, help="Override the directory for research projects.")
    parser.add_argument("--require-docker", action="store_true", help="Reject execution without the Docker sandbox.")
    parser.add_argument("--provider", choices=API_PROVIDERS, help="Select a hosted or local model API provider.")
    parser.add_argument("--model", help="API model or inference endpoint ID.")
    parser.add_argument("--list-models", action="store_true", help="List hosted providers and model presets.")
    parser.add_argument(
        "--domain",
        dest="research_domain",
        choices=["ai_ml", "blockchain_security"],
        help="Research domain profile to apply for this run.",
    )
    parser.add_argument(
        "--external-repo",
        action="append",
        default=[],
        metavar="NAME=PATH",
        help="Register or override an external repository path for domain tool execution.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Console log level for orchestrator output.",
    )
    parser.add_argument("--json", action="store_true", help="Print a machine-readable summary at the end.")
    return parser


def build_subcommand_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ARA platform utilities.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    labs = subparsers.add_parser("labs", help="Inspect configured domain labs.")
    labs.add_argument("--config", dest="config_path", help="Path to config YAML.")
    labs.add_argument("--json", action="store_true", help="Print JSON output.")
    labs_sub = labs.add_subparsers(dest="labs_command", required=True)
    labs_list = labs_sub.add_parser("list", help="List known domain labs.")
    labs_list.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    labs_inspect = labs_sub.add_parser("inspect", help="Inspect one domain lab.")
    labs_inspect.add_argument("lab_id", help="Lab id or legacy alias.")
    labs_inspect.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    labs_onboarding = labs_sub.add_parser("onboarding-plan", help="Print the ABRA, AMRA, and AIRA onboarding plan.")
    labs_onboarding.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    labs_smoke = labs_sub.add_parser("smoke", help="Run short ARA domain smoke contracts.")
    labs_smoke.add_argument("lab_id", nargs="?", help="Optional lab id or legacy alias to smoke.")
    labs_smoke.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    labs_smoke.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="Per-command timeout in seconds for side-effect-free command checks.",
    )
    labs_dispatch = labs_sub.add_parser(
        "dispatch",
        help="Resolve and optionally run a manifest-approved lab command.",
    )
    labs_dispatch.add_argument("--lab", required=True, dest="lab_id", help="Lab id or legacy alias.")
    labs_dispatch.add_argument(
        "--command",
        dest="dispatch_command",
        default="smoke",
        help="Named manifest command to dispatch.",
    )
    labs_dispatch.add_argument(
        "--dry-run",
        action="store_true",
        help="Resolve command policy and safety without executing the external lab command.",
    )
    labs_dispatch.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="Timeout in seconds when executing a side-effect-free command.",
    )
    labs_dispatch.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    legacy = subparsers.add_parser("legacy", help="Inspect read-only legacy project artifacts.")
    legacy.add_argument("--json", action="store_true", help="Print JSON output.")
    legacy.add_argument("--projects-dir", default="projects", help="Legacy ARA projects directory.")
    legacy_sub = legacy.add_subparsers(dest="legacy_command", required=True)
    legacy_list = legacy_sub.add_parser("list", help="List legacy ARA project artifacts.")
    legacy_list.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    legacy_list.add_argument("--projects-dir", default=argparse.SUPPRESS, help="Legacy ARA projects directory.")
    legacy_inspect = legacy_sub.add_parser("inspect", help="Inspect one legacy ARA project artifact.")
    legacy_inspect.add_argument("project", help="Project name under --projects-dir, or a direct project path.")
    legacy_inspect.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    legacy_inspect.add_argument("--projects-dir", default=argparse.SUPPRESS, help="Legacy ARA projects directory.")
    legacy_export = legacy_sub.add_parser("export-sidecar", help="Export a read-only legacy project sidecar bundle.")
    legacy_export.add_argument("project", help="Project name under --projects-dir, or a direct project path.")
    legacy_export.add_argument("--out", required=True, dest="output_dir", help="Output sidecar bundle directory.")
    legacy_export.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    legacy_export.add_argument("--projects-dir", default=argparse.SUPPRESS, help="Legacy ARA projects directory.")

    bundles = subparsers.add_parser("bundles", help="Validate domain result bundles.")
    bundles.add_argument("--json", action="store_true", help="Print JSON output.")
    bundles_sub = bundles.add_subparsers(dest="bundles_command", required=True)
    bundles_validate = bundles_sub.add_parser("validate", help="Validate a result bundle.")
    bundles_validate.add_argument("path", help="Path to a domain result bundle.")
    bundles_validate.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    reproduce = subparsers.add_parser("reproduce", help="Validate or initialize independent reproduction gates.")
    reproduce.add_argument("--json", action="store_true", help="Print JSON output.")
    reproduce_sub = reproduce.add_subparsers(dest="reproduce_command", required=True)
    reproduce_validate = reproduce_sub.add_parser("validate", help="Validate a reproduction bundle.")
    reproduce_validate.add_argument("path", help="Path to a reproduction bundle.")
    reproduce_validate.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    reproduce_run = reproduce_sub.add_parser("run", help="Run the independent reproduction gate.")
    reproduce_run.add_argument("path", help="Path to a reproduction bundle.")
    reproduce_run.add_argument("--out", dest="output_dir", help="Directory for reproduction gate outputs.")
    reproduce_run.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    release = subparsers.add_parser("release", help="Build or validate final release bundles.")
    release.add_argument("--json", action="store_true", help="Print JSON output.")
    release_sub = release.add_subparsers(dest="release_command", required=True)
    release_validate = release_sub.add_parser("validate", help="Validate a release bundle.")
    release_validate.add_argument("path", help="Path to a release bundle.")
    release_validate.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    release_status = release_sub.add_parser("status", help="Evaluate release completion status.")
    release_status.add_argument("path", help="Path to a release bundle.")
    release_status.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    release_build = release_sub.add_parser("build", help="Build a release bundle from validated inputs.")
    release_build.add_argument("--paper", required=True, help="Path to the final paper source or PDF.")
    release_build.add_argument("--result-bundle", required=True, help="Path to a validated domain result bundle.")
    release_build.add_argument("--reproduction-bundle", required=True, help="Path to a validated reproduction bundle.")
    release_build.add_argument("--out", required=True, dest="output_dir", help="Output release bundle directory.")
    release_build.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    projects = subparsers.add_parser("projects", help="Evaluate project-level completion gates.")
    projects.add_argument("--json", action="store_true", help="Print JSON output.")
    projects_sub = projects.add_subparsers(dest="projects_command", required=True)
    projects_complete = projects_sub.add_parser(
        "complete-status",
        help="Evaluate whether a project can be marked completed.",
    )
    projects_complete.add_argument(
        "--release-bundle",
        required=True,
        help="Path to the release bundle that backs project completion.",
    )
    projects_complete.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    drafting = subparsers.add_parser("drafting", help="Build safe draft inputs from result bundles.")
    drafting.add_argument("--json", action="store_true", help="Print JSON output.")
    drafting_sub = drafting.add_subparsers(dest="drafting_command", required=True)
    drafting_context = drafting_sub.add_parser("context", help="Build a claim-backed drafting context.")
    drafting_context.add_argument("bundle", help="Path to a domain result bundle.")
    drafting_context.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    manuscript = subparsers.add_parser("manuscript", help="Generate deterministic manuscript artifacts.")
    manuscript.add_argument("--json", action="store_true", help="Print JSON output.")
    manuscript_sub = manuscript.add_subparsers(dest="manuscript_command", required=True)
    manuscript_math = manuscript_sub.add_parser(
        "math-from-bundle",
        help="Generate a formal math manuscript workspace from an AMRA result bundle.",
    )
    manuscript_math.add_argument("bundle", help="Path to an AMRA result bundle.")
    manuscript_math.add_argument("--project", required=True, help="Project directory name to write under --projects-dir.")
    manuscript_math.add_argument("--projects-dir", default="projects", help="ARA projects directory.")
    manuscript_math.add_argument("--title", help="Override manuscript title.")
    manuscript_math.add_argument("--topic", help="Optional topic metadata for the manifest.")
    manuscript_math.add_argument(
        "--output-subdir",
        default="writing/math_manuscript",
        help="Project-relative output subdirectory for the manuscript workspace.",
    )
    manuscript_math.add_argument("--no-compile", action="store_true", help="Skip English PDF compilation.")
    manuscript_math.add_argument("--no-chinese", action="store_true", help="Skip Chinese companion generation.")
    manuscript_math.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    literature = subparsers.add_parser("literature", help="Prepare literature scouting seeds.")
    literature.add_argument("--json", action="store_true", help="Print JSON output.")
    literature_sub = literature.add_subparsers(dest="literature_command", required=True)
    literature_scout = literature_sub.add_parser("scout", help="Create deterministic search seeds for a topic.")
    literature_scout.add_argument("--topic", required=True, help="Research topic for literature scouting.")
    literature_scout.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    literature_scout.add_argument(
        "--memory",
        dest="memory_path",
        default=str(default_literature_memory_path()),
        help="Persistent literature memory JSON path. Defaults to the repo-local ARA memory store.",
    )
    literature_scout.add_argument(
        "--no-memory",
        action="store_true",
        help="Disable reading and updating persistent literature memory for this scout run.",
    )
    literature_scout.add_argument("--out", dest="output_dir", help="Directory for literature gate artifacts.")
    literature_scout.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    ideas = subparsers.add_parser("ideas", help="Run early idea gates.")
    ideas.add_argument("--json", action="store_true", help="Print JSON output.")
    ideas_sub = ideas.add_subparsers(dest="ideas_command", required=True)
    ideas_evaluate = ideas_sub.add_parser("evaluate", help="Evaluate whether an idea is structurally ready.")
    ideas_evaluate.add_argument("path", help="Path to a Markdown or text idea file.")
    ideas_evaluate.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    ideas_evaluate.add_argument(
        "--memory",
        dest="memory_path",
        default=str(default_literature_memory_path()),
        help="Persistent literature memory JSON path to reuse for novelty matching.",
    )
    ideas_evaluate.add_argument(
        "--no-memory",
        action="store_true",
        help="Disable persistent literature memory for this novelty run.",
    )
    ideas_evaluate.add_argument("--out", dest="output_dir", help="Directory for novelty_assessment.json.")
    ideas_evaluate.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    pipeline = subparsers.add_parser("pipeline", help="Inspect and dry-run feature-flagged pipeline contracts.")
    pipeline.add_argument("--config", dest="config_path", help="Path to config YAML.")
    pipeline.add_argument("--json", action="store_true", help="Print JSON output.")
    pipeline_sub = pipeline.add_subparsers(dest="pipeline_command", required=True)
    pipeline_contract = pipeline_sub.add_parser("contract", help="Evaluate the bundle-backed pipeline contract.")
    pipeline_contract.add_argument("--topic", default="", help="Research topic for literature scouting.")
    pipeline_contract.add_argument("--idea", help="Path to the idea Markdown/text used by the novelty gate.")
    pipeline_contract.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    pipeline_contract.add_argument("--lab", dest="lab_id", help="Lab id to dispatch through research_lab.yaml.")
    pipeline_contract.add_argument("--dispatch-mode", default="smoke", help="Mode to include in the planned lab command.")
    pipeline_contract.add_argument("--result-bundle", help="Path to a domain result bundle.")
    pipeline_contract.add_argument("--paper", help="Path to the paper source or PDF for release building.")
    pipeline_contract.add_argument("--reproduction-bundle", help="Path to a reproduction bundle.")
    pipeline_contract.add_argument("--release-out", help="Output directory for release bundle build validation.")
    pipeline_contract.add_argument("--release-bundle", help="Path to an existing release bundle.")
    pipeline_contract.add_argument(
        "--enable-bundle-backed",
        dest="bundle_backed",
        action="store_true",
        default=None,
        help="Enable the bundle-backed contract for this evaluation.",
    )
    pipeline_contract.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    pipeline_run = pipeline_sub.add_parser("run", help="Run the bundle-backed orchestrator path.")
    pipeline_run.add_argument("--topic", default="", help="Research topic for literature scouting.")
    pipeline_run.add_argument("--idea", help="Path to the idea Markdown/text used by the novelty gate.")
    pipeline_run.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    pipeline_run.add_argument("--lab", dest="lab_id", help="Lab id to dispatch through research_lab.yaml.")
    pipeline_run.add_argument("--dispatch-mode", default="smoke", help="Mode to include in the planned lab command.")
    pipeline_run.add_argument("--result-bundle", help="Path to a domain result bundle.")
    pipeline_run.add_argument("--paper", help="Path to the paper source or PDF for release building.")
    pipeline_run.add_argument("--reproduction-bundle", help="Path to a reproduction bundle.")
    pipeline_run.add_argument("--release-out", help="Output directory for release bundle build validation.")
    pipeline_run.add_argument("--release-bundle", help="Path to an existing release bundle.")
    pipeline_run.add_argument("--name", "--project-name", dest="project_name", help="Project directory name.")
    pipeline_run.add_argument(
        "--bundle-backed",
        dest="bundle_backed",
        action="store_true",
        default=None,
        help="Enable the bundle-backed orchestrator path for this dry-run.",
    )
    pipeline_run.add_argument(
        "--dry-run",
        action="store_true",
        help="Evaluate stages and fixture bundles without running external lab commands.",
    )
    pipeline_run.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="Timeout in seconds for local lab bundle execution.",
    )
    pipeline_run.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")

    catalog = subparsers.add_parser("catalog", help="Build machine-readable ARA status catalogs.")
    catalog.add_argument("--config", dest="config_path", help="Path to config YAML.")
    catalog.add_argument("--json", action="store_true", help="Print JSON output.")
    catalog_sub = catalog.add_subparsers(dest="catalog_command", required=True)
    catalog_build = catalog_sub.add_parser("build", help="Build the ARA project status catalog.")
    catalog_build.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    catalog_build.add_argument("--out", dest="output_path", help="Write catalog JSON to this path.")
    catalog_build.add_argument("--root", dest="root", help="Workspace root to scan. Defaults to this ARA repo.")
    catalog_build.add_argument("--projects-dir", default=argparse.SUPPRESS, help="Legacy projects directory.")
    catalog_build.add_argument("--smoke-report", dest="smoke_report", help="Optional prior labs smoke JSON report.")
    catalog_harness = catalog_sub.add_parser(
        "harness-status",
        help="Audit engineering-harness reports against roadmap task statuses.",
    )
    catalog_harness.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    catalog_harness.add_argument("--root", dest="root", help="Workspace root. Defaults to this ARA repo.")
    catalog_harness.add_argument("--roadmap", dest="roadmap_path", help="Roadmap YAML path.")
    catalog_harness.add_argument("--reports-dir", dest="reports_dir", help="Engineering harness task report directory.")
    catalog_harness.add_argument(
        "--apply",
        action="store_true",
        help="Update roadmap task statuses to completed when backed by passed reports.",
    )

    dashboard = subparsers.add_parser("dashboard", help="Build a unified ARA operator dashboard.")
    dashboard.add_argument("--config", dest="config_path", help="Path to config YAML.")
    dashboard.add_argument("--json", action="store_true", help="Print JSON output.")
    dashboard_sub = dashboard.add_subparsers(dest="dashboard_command", required=True)
    dashboard_build = dashboard_sub.add_parser("build", help="Build Markdown and JSON dashboard outputs.")
    dashboard_build.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    dashboard_build.add_argument("--out", dest="output_path", help="Write Markdown dashboard to this path.")
    dashboard_build.add_argument("--root", dest="root", help="Workspace root to scan. Defaults to this ARA repo.")
    dashboard_build.add_argument("--projects-dir", default=argparse.SUPPRESS, help="Legacy projects directory.")
    dashboard_build.add_argument("--smoke-report", dest="smoke_report", help="Optional prior labs smoke JSON report.")

    migration = subparsers.add_parser("migration", help="Run ARA migration compatibility checks.")
    migration.add_argument("--json", action="store_true", help="Print JSON output.")
    migration_sub = migration.add_subparsers(dest="migration_command", required=True)
    migration_check = migration_sub.add_parser(
        "check-rename",
        help="Check physical repository rename compatibility.",
    )
    migration_check.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    migration_check.add_argument("--root", dest="root", help="Workspace root to inspect. Defaults to this ARA repo.")

    top_venue = subparsers.add_parser("top-venue", help="Inspect top-tier venue control profiles.")
    top_venue.add_argument("--json", action="store_true", help="Print JSON output.")
    top_venue_sub = top_venue.add_subparsers(dest="top_venue_command", required=True)
    top_venue_profiles = top_venue_sub.add_parser(
        "profiles",
        help="Print the built-in top-venue domain, venue, contribution, risk, and submission schemas.",
    )
    top_venue_profiles.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    top_venue_profiles.add_argument(
        "--validate",
        action="store_true",
        help="Include validation result for the built-in profile catalog.",
    )
    top_venue_validate = top_venue_sub.add_parser("validate", help="Validate the built-in top-venue profile catalog.")
    top_venue_validate.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    top_venue_export = top_venue_sub.add_parser(
        "export",
        help="Write profile handoff seed files for a selected domain and venue.",
    )
    top_venue_export.add_argument("--domain", default="ai_ml", dest="domain_id", help="Built-in domain profile id.")
    top_venue_export.add_argument(
        "--venue",
        default="generic_top_tier",
        dest="venue_id",
        help="Built-in venue profile id.",
    )
    top_venue_export.add_argument("--out", required=True, dest="output_dir", help="Output directory.")
    top_venue_export.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    top_venue_contribution = top_venue_sub.add_parser(
        "contribution-model",
        help="Build contribution alignment and venue-fit artifacts from a validated result bundle.",
    )
    top_venue_contribution.add_argument("bundle", help="Path to a domain result bundle.")
    top_venue_contribution.add_argument("--topic", help="Research topic for literature/prior-art alignment.")
    top_venue_contribution.add_argument("--domain", dest="domain_id", help="Built-in domain profile id.")
    top_venue_contribution.add_argument(
        "--venue",
        default="generic_top_tier",
        dest="venue_id",
        help="Built-in venue profile id.",
    )
    top_venue_contribution.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    top_venue_contribution.add_argument(
        "--memory",
        dest="memory_path",
        default=str(default_literature_memory_path()),
        help="Persistent literature memory JSON path to reuse.",
    )
    top_venue_contribution.add_argument("--no-memory", action="store_true", help="Disable literature memory reuse.")
    top_venue_contribution.add_argument("--out", dest="output_dir", help="Output directory for public handoff files.")
    top_venue_contribution.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    top_venue_deepening = top_venue_sub.add_parser(
        "deepening-plan",
        help="Route weak contribution/evidence signals into domain lab task packages.",
    )
    top_venue_deepening.add_argument("bundle", help="Path to a domain result bundle.")
    top_venue_deepening.add_argument("--topic", help="Research topic for literature/prior-art alignment.")
    top_venue_deepening.add_argument("--domain", dest="domain_id", help="Built-in domain profile id.")
    top_venue_deepening.add_argument(
        "--venue",
        default="generic_top_tier",
        dest="venue_id",
        help="Built-in venue profile id.",
    )
    top_venue_deepening.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    top_venue_deepening.add_argument(
        "--memory",
        dest="memory_path",
        default=str(default_literature_memory_path()),
        help="Persistent literature memory JSON path to reuse.",
    )
    top_venue_deepening.add_argument("--no-memory", action="store_true", help="Disable literature memory reuse.")
    top_venue_deepening.add_argument("--out", dest="output_dir", help="Output directory for deepening plan files.")
    top_venue_deepening.add_argument(
        "--task-output-root",
        dest="task_output_root",
        help="Root directory used when resolving lab bundle output paths.",
    )
    top_venue_deepening.add_argument(
        "--config",
        dest="config_path",
        help="Optional config YAML for lab registry path resolution.",
    )
    top_venue_deepening.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    top_venue_scoring = top_venue_sub.add_parser(
        "evidence-score",
        help="Score bundle claims against venue, prior-art, reference, and release readiness gates.",
    )
    top_venue_scoring.add_argument("bundle", help="Path to a domain result bundle.")
    top_venue_scoring.add_argument("--topic", help="Research topic for literature/prior-art alignment.")
    top_venue_scoring.add_argument("--domain", dest="domain_id", help="Built-in domain profile id.")
    top_venue_scoring.add_argument(
        "--venue",
        default="generic_top_tier",
        dest="venue_id",
        help="Built-in venue profile id.",
    )
    top_venue_scoring.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    top_venue_scoring.add_argument(
        "--memory",
        dest="memory_path",
        default=str(default_literature_memory_path()),
        help="Persistent literature memory JSON path to reuse.",
    )
    top_venue_scoring.add_argument("--no-memory", action="store_true", help="Disable literature memory reuse.")
    top_venue_scoring.add_argument("--reference-audit", dest="reference_audit_path", help="Optional reference audit JSON.")
    top_venue_scoring.add_argument("--release-bundle", dest="release_bundle", help="Optional release bundle path.")
    top_venue_scoring.add_argument("--out", dest="output_dir", help="Output directory for evidence score files.")
    top_venue_scoring.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    top_venue_handoff = top_venue_sub.add_parser(
        "private-handoff",
        help="Write a pointer-only manuscript handoff bundle.",
    )
    top_venue_handoff.add_argument("bundle", help="Path to a domain result bundle.")
    top_venue_handoff.add_argument("--project", required=True, help="Project id for the manuscript workspace.")
    top_venue_handoff.add_argument("--topic", help="Research topic for literature/prior-art alignment.")
    top_venue_handoff.add_argument("--domain", dest="domain_id", help="Built-in domain profile id.")
    top_venue_handoff.add_argument(
        "--venue",
        default="generic_top_tier",
        dest="venue_id",
        help="Built-in venue profile id.",
    )
    top_venue_handoff.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    top_venue_handoff.add_argument(
        "--memory",
        dest="memory_path",
        default=str(default_literature_memory_path()),
        help="Persistent literature memory JSON path to reuse.",
    )
    top_venue_handoff.add_argument("--no-memory", action="store_true", help="Disable literature memory reuse.")
    top_venue_handoff.add_argument("--reference-audit", dest="reference_audit_path", help="Optional reference audit JSON.")
    top_venue_handoff.add_argument("--release-bundle", dest="release_bundle", help="Optional release bundle path.")
    top_venue_handoff.add_argument(
        "--private-workspace",
        dest="private_workspace",
        help="Pointer path to a manuscript workspace for this project.",
    )
    top_venue_handoff.add_argument("--out", required=True, dest="output_dir", help="Output directory for handoff bundle.")
    top_venue_handoff.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    top_venue_loop = top_venue_sub.add_parser(
        "improve-loop",
        help="Run evidence scoring, domain-lab deepening, rescoring, and manuscript handoff as a closed loop.",
    )
    top_venue_loop.add_argument("bundle", help="Path to a domain result bundle.")
    top_venue_loop.add_argument("--project", required=True, help="Project id for the manuscript workspace.")
    top_venue_loop.add_argument("--topic", help="Research topic for literature/prior-art alignment.")
    top_venue_loop.add_argument("--domain", dest="domain_id", help="Built-in domain profile id.")
    top_venue_loop.add_argument(
        "--venue",
        default="generic_top_tier",
        dest="venue_id",
        help="Built-in venue profile id.",
    )
    top_venue_loop.add_argument("--papers", help="Optional JSON file with imported paper metadata.")
    top_venue_loop.add_argument(
        "--memory",
        dest="memory_path",
        default=str(default_literature_memory_path()),
        help="Persistent literature memory JSON path to reuse.",
    )
    top_venue_loop.add_argument("--no-memory", action="store_true", help="Disable literature memory reuse.")
    top_venue_loop.add_argument("--reference-audit", dest="reference_audit_path", help="Optional reference audit JSON.")
    top_venue_loop.add_argument("--release-bundle", dest="release_bundle", help="Optional release bundle path.")
    top_venue_loop.add_argument(
        "--private-workspace",
        dest="private_workspace",
        help="Pointer path to ara-manuscript-private/workspaces/<project>.",
    )
    top_venue_loop.add_argument(
        "--max-iterations",
        type=int,
        default=3,
        help="Maximum score/dispatch/rescore loop iterations.",
    )
    top_venue_loop.add_argument(
        "--max-dispatches-per-iteration",
        type=int,
        default=1,
        help="Maximum lab bundle commands to run in each iteration.",
    )
    top_venue_loop.add_argument(
        "--max-total-dispatches",
        type=int,
        help="Optional total lab bundle command budget across all iterations.",
    )
    top_venue_loop.add_argument(
        "--evidence-goal",
        choices=["private-handoff", "release-ready", "gap-closure", "evidence-progress"],
        default="private-handoff",
        help=(
            "Closed-loop stopping target: strict private handoff, release readiness, "
            "all modeled evidence gaps closed, or any measurable evidence progress."
        ),
    )
    top_venue_loop.add_argument(
        "--max-stagnant-iterations",
        type=int,
        default=2,
        help="Stop after this many consecutive rescore iterations without evidence progress. Use 0 to disable.",
    )
    top_venue_loop.add_argument(
        "--time-budget-seconds",
        type=float,
        help="Optional wall-clock budget for the closed loop.",
    )
    top_venue_loop.add_argument(
        "--dispatch-timeout-seconds",
        type=float,
        default=60.0,
        help="Timeout for each dispatched lab bundle command.",
    )
    top_venue_loop.add_argument(
        "--plan-only",
        action="store_true",
        help="Score and plan without executing domain-lab deepening commands.",
    )
    top_venue_loop.add_argument(
        "--config",
        dest="config_path",
        help="Optional config YAML for lab registry path resolution.",
    )
    top_venue_loop.add_argument("--out", required=True, dest="output_dir", help="Output directory for loop artifacts.")
    top_venue_loop.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output.")
    return parser

def _print_payload(payload: dict[str, object], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    for key, value in payload.items():
        if isinstance(value, (dict, list)):
            print(f"{key}: {json.dumps(value, ensure_ascii=False)}")
        else:
            print(f"{key}: {value}")


def _load_subcommand_config(config_path: str | None) -> dict[str, object]:
    try:
        return load_config(config_path)
    except FileNotFoundError:
        if config_path:
            raise
        return {}
    except (KeyError, TypeError):
        if not config_path:
            raise
        raw_cfg = yaml.safe_load(Path(config_path).expanduser().read_text(encoding="utf-8"))
        return raw_cfg if isinstance(raw_cfg, dict) else {}


def _resolve_pipeline_run_topic(topic: str, idea_path: str | None) -> str:
    topic_text = str(topic or "").strip()
    if topic_text or not idea_path:
        return topic_text
    path = Path(idea_path).expanduser()
    if not path.exists():
        return ""
    return extract_idea_topic(path.read_text(encoding="utf-8"))


def _resolve_topic(parser: argparse.ArgumentParser, args: argparse.Namespace) -> str:
    positional = str(args.topic_arg or "").strip()
    flagged = str(args.topic_flag or "").strip()
    if positional and flagged and positional != flagged:
        parser.error("Provide the topic either positionally or with --topic, not both with different values.")
    return flagged or positional


def _configure_logging(level_name: str) -> None:
    logging.basicConfig(level=getattr(logging, level_name), format="[ARA] %(message)s")


def _handle_subcommand(argv: Sequence[str]) -> int:
    parser = build_subcommand_parser()
    args = parser.parse_args(list(argv))

    if args.command == "labs":
        cfg = _load_subcommand_config(args.config_path)
        base_dir = Path(args.config_path).expanduser().resolve().parent if args.config_path else None
        registry = LabRegistry.from_config(cfg, base_dir=base_dir)
        if args.labs_command == "list":
            payload = {"labs": [entry.to_dict() for entry in registry.list()]}
            _print_payload(payload, args.json)
            return 0
        if args.labs_command == "inspect":
            entry = registry.inspect(args.lab_id)
            payload = entry.to_dict()
            _print_payload(payload, args.json)
            return 0 if entry.valid else 1
        if args.labs_command == "onboarding-plan":
            payload = build_onboarding_plan(registry)
            _print_payload(payload, args.json)
            return 0
        if args.labs_command == "smoke":
            try:
                payload = run_domain_smoke_contracts(registry, lab_id=args.lab_id, timeout_seconds=args.timeout)
            except ValueError as exc:
                payload = {
                    "schema_version": "ara.domain_smoke_contracts.v1",
                    "status": "error",
                    "error": str(exc),
                }
                _print_payload(payload, args.json)
                return 2
            _print_payload(payload, args.json)
            return 0
        if args.labs_command == "dispatch":
            entry = registry.inspect(args.lab_id)
            payload = dispatch_lab_command(
                entry,
                command_name=args.dispatch_command,
                dry_run=args.dry_run,
                timeout_seconds=args.timeout,
            )
            _print_payload(payload, args.json)
            if args.dry_run:
                return 0
            return 0 if payload["status"] == "passed" else 1

    if args.command == "legacy":
        projects_dir = Path(args.projects_dir)
        if args.legacy_command == "list":
            snapshots = list_legacy_projects(projects_dir)
            payload = {
                "summary": legacy_project_summary(snapshots),
                "projects": [snapshot.to_dict() for snapshot in snapshots],
            }
            _print_payload(payload, args.json)
            return 0
        if args.legacy_command == "inspect":
            project_arg = Path(args.project).expanduser()
            project_path = project_arg if project_arg.exists() or project_arg.is_absolute() else projects_dir / args.project
            snapshot = inspect_legacy_project(project_path)
            _print_payload(snapshot.to_dict(), args.json)
            return 0 if snapshot.compatible else 1
        if args.legacy_command == "export-sidecar":
            project_arg = Path(args.project).expanduser()
            project_path = project_arg if project_arg.exists() or project_arg.is_absolute() else projects_dir / args.project
            result = export_legacy_sidecar(project_path, args.output_dir)
            _print_payload(result.to_dict(), args.json)
            return 0 if result.valid else 1

    if args.command == "bundles" and args.bundles_command == "validate":
        result = validate_result_bundle(args.path)
        _print_payload(result.to_dict(), args.json)
        return 0 if result.valid else 1

    if args.command == "reproduce":
        if args.reproduce_command == "validate":
            result = validate_reproduction_bundle(args.path)
            _print_payload(result.to_dict(), args.json)
            return 0 if result.valid else 1
        if args.reproduce_command == "run":
            result = run_reproduction_check(args.path, output_dir=args.output_dir)
            _print_payload(result.to_dict(), args.json)
            return 0 if result.validation_valid and result.project_completion_allowed else 1

    if args.command == "release":
        if args.release_command == "validate":
            result = validate_release_bundle(args.path)
            _print_payload(result.to_dict(), args.json)
            return 0 if result.valid else 1
        if args.release_command == "status":
            result = evaluate_release_completion_status(args.path)
            _print_payload(result.to_dict(), args.json)
            return 0 if result.completed else 1
        if args.release_command == "build":
            result = build_release_bundle(
                paper=args.paper,
                result_bundle=args.result_bundle,
                reproduction_bundle=args.reproduction_bundle,
                out=args.output_dir,
            )
            _print_payload(result.to_dict(), args.json)
            return 0 if result.valid else 1

    if args.command == "projects":
        if args.projects_command == "complete-status":
            result = evaluate_project_completion_status(args.release_bundle)
            _print_payload(result.to_dict(), args.json)
            return 0 if result.completed else 1

    if args.command == "drafting" and args.drafting_command == "context":
        context = build_claim_backed_drafting_context(args.bundle)
        _print_payload(context.to_dict(), args.json)
        return 0 if context.valid or context.reportable else 1

    if args.command == "manuscript" and args.manuscript_command == "math-from-bundle":
        project_root = Path(args.projects_dir).expanduser() / args.project
        payload = build_math_manuscript_from_result_bundle(
            args.bundle,
            project_root=project_root,
            project_name=args.project,
            title=args.title,
            topic=args.topic,
            output_subdir=args.output_subdir,
            compile_pdf=not args.no_compile,
            build_chinese=not args.no_chinese,
        )
        _print_payload(payload, args.json)
        return 0 if payload.get("status") == "completed" else 1

    if args.command == "top-venue":
        if args.top_venue_command == "profiles":
            payload = build_top_venue_profile_catalog()
            if args.validate:
                payload["validation"] = validate_top_venue_profile_catalog(payload).to_dict()
            _print_payload(payload, args.json)
            return 0
        if args.top_venue_command == "validate":
            payload = validate_top_venue_profile_catalog().to_dict()
            _print_payload(payload, args.json)
            return 0 if payload["valid"] else 1
        if args.top_venue_command == "export":
            try:
                payload = export_top_venue_profiles(
                    args.output_dir,
                    domain_id=args.domain_id,
                    venue_id=args.venue_id,
                )
            except KeyError as exc:
                payload = {
                    "schema_version": "ara.top_venue.profile_export.v1",
                    "status": "error",
                    "error": str(exc),
                }
                _print_payload(payload, args.json)
                return 2
            _print_payload(payload, args.json)
            return 0
        if args.top_venue_command == "contribution-model":
            try:
                result = build_contribution_model(
                    args.bundle,
                    topic=args.topic,
                    domain_id=args.domain_id,
                    venue_id=args.venue_id,
                    metadata_path=args.papers,
                    memory_path=None if args.no_memory else args.memory_path,
                )
                if args.output_dir:
                    result = write_contribution_model_artifacts(result, args.output_dir)
                payload = result.to_dict()
            except KeyError as exc:
                payload = {
                    "schema_version": "ara.contribution_model.v1",
                    "status": "error",
                    "error": str(exc),
                }
                _print_payload(payload, args.json)
                return 2
            _print_payload(payload, args.json)
            return 0 if payload["contribution_alignment"] else 1
        if args.top_venue_command == "deepening-plan":
            try:
                cfg = _load_subcommand_config(args.config_path) if args.config_path else {}
                base_dir = Path(args.config_path).expanduser().resolve().parent if args.config_path else None
                registry = LabRegistry.from_config(cfg, base_dir=base_dir)
                plan = build_research_deepening_plan(
                    args.bundle,
                    topic=args.topic,
                    domain_id=args.domain_id,
                    venue_id=args.venue_id,
                    metadata_path=args.papers,
                    memory_path=None if args.no_memory else args.memory_path,
                    lab_registry=registry,
                    task_output_root=args.task_output_root,
                )
                if args.output_dir:
                    plan = write_research_deepening_plan_artifacts(plan, args.output_dir)
                payload = plan.to_dict()
            except KeyError as exc:
                payload = {
                    "schema_version": "ara.research_deepening_plan.v1",
                    "status": "error",
                    "error": str(exc),
                }
                _print_payload(payload, args.json)
                return 2
            _print_payload(payload, args.json)
            return 0 if payload["task_packages"] else 1
        if args.top_venue_command == "evidence-score":
            try:
                result = score_claim_evidence(
                    args.bundle,
                    topic=args.topic,
                    domain_id=args.domain_id,
                    venue_id=args.venue_id,
                    metadata_path=args.papers,
                    memory_path=None if args.no_memory else args.memory_path,
                    reference_audit_path=args.reference_audit_path,
                    release_bundle=args.release_bundle,
                )
                if args.output_dir:
                    result = write_claim_evidence_score_artifacts(result, args.output_dir)
                payload = result.to_dict()
            except KeyError as exc:
                payload = {
                    "schema_version": "ara.claim_evidence_scoring.v1",
                    "status": "error",
                    "error": str(exc),
                }
                _print_payload(payload, args.json)
                return 2
            _print_payload(payload, args.json)
            return 0 if payload["summary"]["private_handoff_ready"] else 1
        if args.top_venue_command == "private-handoff":
            try:
                result = build_private_manuscript_handoff(
                    args.bundle,
                    project=args.project,
                    output_dir=args.output_dir,
                    private_workspace=args.private_workspace,
                    topic=args.topic,
                    domain_id=args.domain_id,
                    venue_id=args.venue_id,
                    metadata_path=args.papers,
                    memory_path=None if args.no_memory else args.memory_path,
                    reference_audit_path=args.reference_audit_path,
                    release_bundle=args.release_bundle,
                )
                payload = result.to_dict()
            except KeyError as exc:
                payload = {
                    "schema_version": "ara.private_manuscript_handoff.v1",
                    "status": "error",
                    "error": str(exc),
                }
                _print_payload(payload, args.json)
                return 2
            _print_payload(payload, args.json)
            return 0 if payload["private_handoff_ready"] else 1
        if args.top_venue_command == "improve-loop":
            try:
                cfg = _load_subcommand_config(args.config_path) if args.config_path else {}
                base_dir = Path(args.config_path).expanduser().resolve().parent if args.config_path else None
                registry = LabRegistry.from_config(cfg, base_dir=base_dir)
                result = run_top_venue_improvement_loop(
                    args.bundle,
                    project=args.project,
                    output_dir=args.output_dir,
                    topic=args.topic,
                    domain_id=args.domain_id,
                    venue_id=args.venue_id,
                    metadata_path=args.papers,
                    memory_path=None if args.no_memory else args.memory_path,
                    reference_audit_path=args.reference_audit_path,
                    release_bundle=args.release_bundle,
                    private_workspace=args.private_workspace,
                    lab_registry=registry,
                    max_iterations=args.max_iterations,
                    max_dispatches_per_iteration=args.max_dispatches_per_iteration,
                    max_total_dispatches=args.max_total_dispatches,
                    evidence_goal=args.evidence_goal,
                    max_stagnant_iterations=args.max_stagnant_iterations,
                    time_budget_seconds=args.time_budget_seconds,
                    dispatch_timeout_seconds=args.dispatch_timeout_seconds,
                    execute_deepening=not args.plan_only,
                )
                payload = result.to_dict()
            except (KeyError, ValueError) as exc:
                payload = {
                    "schema_version": "ara.top_venue_improvement_loop.v1",
                    "status": "error",
                    "error": str(exc),
                }
                _print_payload(payload, args.json)
                return 2
            _print_payload(payload, args.json)
            return 0 if payload["private_handoff_ready"] else 1

    if args.command == "literature" and args.literature_command == "scout":
        memory_path = None if args.no_memory else args.memory_path
        report = build_literature_report(
            args.topic,
            metadata_path=args.papers,
            memory_path=memory_path,
            persist_memory=memory_path is not None,
        )
        if args.output_dir:
            report = write_literature_artifacts(report, args.output_dir)
        _print_payload(report.to_dict(), args.json)
        return 0

    if args.command == "ideas" and args.ideas_command == "evaluate":
        path = Path(args.path).expanduser()
        memory_path = None if args.no_memory else args.memory_path
        assessment = assess_idea_text(
            path.read_text(encoding="utf-8"), metadata_path=args.papers, memory_path=memory_path
        )
        payload = assessment.to_dict()
        if args.output_dir:
            output_path = Path(args.output_dir).expanduser() / "novelty_assessment.json"
            write_novelty_assessment(assessment, output_path)
            payload["output_file"] = str(output_path)
        _print_payload(payload, args.json)
        return 0 if assessment.decision == "accept" else 1

    if args.command == "pipeline" and args.pipeline_command == "contract":
        cfg = _load_subcommand_config(args.config_path)
        base_dir = Path(args.config_path).expanduser().resolve().parent if args.config_path else None
        registry = LabRegistry.from_config(cfg, base_dir=base_dir)
        result = evaluate_bundle_backed_pipeline_contract(
            topic=args.topic,
            cfg=cfg,
            enabled=args.bundle_backed,
            idea_path=args.idea,
            papers=args.papers,
            lab_id=args.lab_id,
            lab_registry=registry,
            dispatch_mode=args.dispatch_mode,
            result_bundle=args.result_bundle,
            paper=args.paper,
            reproduction_bundle=args.reproduction_bundle,
            release_output=args.release_out,
            release_bundle=args.release_bundle,
        )
        payload = result.to_dict()
        _print_payload(payload, args.json)
        return 0 if result.final_state in {"completed", "legacy", "pending"} else 1

    if args.command == "pipeline" and args.pipeline_command == "run":
        cfg = _load_subcommand_config(args.config_path)
        if not bundle_backed_pipeline_enabled(cfg, explicit=args.bundle_backed):
            parser.error("pipeline run requires --bundle-backed or pipeline.bundle_backed.enabled=true in config.")
        if not isinstance(cfg.get("output"), dict) or not cfg["output"].get("projects_dir"):
            parser.error("pipeline run requires config output.projects_dir.")

        base_dir = Path(args.config_path).expanduser().resolve().parent if args.config_path else None
        registry = LabRegistry.from_config(cfg, base_dir=base_dir)
        topic = _resolve_pipeline_run_topic(args.topic, args.idea)
        default_project = "bundle-backed-dry-run" if args.dry_run else "bundle-backed-execution"
        project_name = resolve_project_name(topic or default_project, args.project_name)
        orchestrator = Orchestrator(cfg, project_name, config_path=args.config_path)
        if args.dry_run:
            payload = orchestrator.run_bundle_backed_dry_run(
                topic=topic,
                enabled=args.bundle_backed,
                idea_path=args.idea,
                papers=args.papers,
                lab_id=args.lab_id,
                lab_registry=registry,
                dispatch_mode=args.dispatch_mode,
                result_bundle=args.result_bundle,
                paper=args.paper,
                reproduction_bundle=args.reproduction_bundle,
                release_output=args.release_out,
                release_bundle=args.release_bundle,
            )
        else:
            if args.result_bundle:
                parser.error("non-dry-run pipeline run produces its result bundle from --lab; omit --result-bundle.")
            if not args.lab_id:
                parser.error("non-dry-run pipeline run requires --lab.")
            payload = orchestrator.run_bundle_backed_execution(
                topic=topic,
                enabled=args.bundle_backed,
                idea_path=args.idea,
                papers=args.papers,
                lab_id=args.lab_id,
                lab_registry=registry,
                dispatch_mode=args.dispatch_mode,
                paper=args.paper,
                reproduction_bundle=args.reproduction_bundle,
                release_output=args.release_out,
                release_bundle=args.release_bundle,
                timeout_seconds=args.timeout,
            )
        _print_payload(payload, args.json)
        return 0 if payload["state"] in {"completed", "pending"} else 1

    if args.command == "catalog":
        if args.catalog_command == "build":
            cfg = _load_subcommand_config(args.config_path)
            base_dir = Path(args.config_path).expanduser().resolve().parent if args.config_path else None
            registry = LabRegistry.from_config(cfg, base_dir=base_dir)
            projects_dir = getattr(args, "projects_dir", None)
            if projects_dir is None:
                output_cfg = cfg.get("output", {}) if isinstance(cfg, dict) else {}
                projects_dir = output_cfg.get("projects_dir", "projects") if isinstance(output_cfg, dict) else "projects"
            payload = build_project_status_catalog(
                root=getattr(args, "root", None),
                projects_dir=projects_dir,
                cfg=cfg,
                lab_registry=registry,
                smoke_report_path=getattr(args, "smoke_report", None),
            )
            if args.output_path:
                output_path = Path(args.output_path).expanduser().resolve()
                payload = {**payload, "output_file": str(output_path)}
                write_project_status_catalog(payload, output_path)
            _print_payload(payload, args.json)
            return 0
        if args.catalog_command == "harness-status":
            if args.apply:
                payload = apply_harness_status_reconciliation(
                    root=getattr(args, "root", None),
                    roadmap_path=getattr(args, "roadmap_path", None),
                    reports_dir=getattr(args, "reports_dir", None),
                )
            else:
                payload = build_harness_status_audit(
                    root=getattr(args, "root", None),
                    roadmap_path=getattr(args, "roadmap_path", None),
                    reports_dir=getattr(args, "reports_dir", None),
                )
            _print_payload(payload, args.json)
            return 0 if not payload["proposed_updates"] else 1

    if args.command == "dashboard":
        if args.dashboard_command == "build":
            cfg = _load_subcommand_config(args.config_path)
            base_dir = Path(args.config_path).expanduser().resolve().parent if args.config_path else None
            registry = LabRegistry.from_config(cfg, base_dir=base_dir)
            projects_dir = getattr(args, "projects_dir", None)
            if projects_dir is None:
                output_cfg = cfg.get("output", {}) if isinstance(cfg, dict) else {}
                projects_dir = output_cfg.get("projects_dir", "projects") if isinstance(output_cfg, dict) else "projects"
            payload = build_unified_dashboard(
                root=getattr(args, "root", None),
                projects_dir=projects_dir,
                cfg=cfg,
                lab_registry=registry,
                smoke_report_path=getattr(args, "smoke_report", None),
            )
            if args.output_path:
                output_path = write_unified_dashboard_markdown(payload, args.output_path)
                payload = {**payload, "markdown_output_file": str(output_path)}
            if args.json:
                _print_payload(payload, True)
            else:
                print(render_unified_dashboard_markdown(payload), end="")
            return 0

    if args.command == "migration":
        if args.migration_command == "check-rename":
            payload = build_rename_compatibility_report(root=getattr(args, "root", None))
            _print_payload(payload, args.json)
            return 0 if payload["status"] == "ok" else 1

    parser.error("Unsupported subcommand.")
    return 2


def _build_summary(
    cfg: dict[str, object],
    project_name: str,
    topic: str,
    results: dict[str, object],
    start_from: str,
    stop_after: str | None,
) -> dict[str, object]:
    state = "completed"
    if any(isinstance(result, dict) and result.get("status") == "error" for result in results.values()):
        state = "error"
    elif stop_after and results.get(stop_after, {}).get("status") == "skipped":
        state = "partial"
    return {
        "project_name": project_name,
        "project_root": (Path(str(cfg["output"]["projects_dir"])) / project_name).as_posix(),
        "topic": topic,
        "start_from": start_from,
        "stop_after": stop_after,
        "state": state,
        "stages": results,
    }


def _apply_runtime_overrides(parser: argparse.ArgumentParser, cfg: dict[str, object], args: argparse.Namespace) -> None:
    if args.research_domain:
        cfg["research_domain"] = args.research_domain

    if not args.external_repo:
        return
    repos = cfg.setdefault("external_repositories", {})
    if not isinstance(repos, dict):
        parser.error("config external_repositories must be a mapping when --external-repo is used.")
    for item in args.external_repo:
        if "=" not in item:
            parser.error("--external-repo must use NAME=PATH format.")
        name, path = item.split("=", 1)
        name = name.strip()
        path = path.strip()
        if not name or not path:
            parser.error("--external-repo must use NAME=PATH format with non-empty values.")
        existing = repos.get(name)
        if isinstance(existing, dict):
            existing["path"] = path
        else:
            repos[name] = {"path": path}


def main(argv: Sequence[str] | None = None) -> int:
    argv_list = list(argv) if argv is not None else sys.argv[1:]
    if argv_list and argv_list[0] in SUBCOMMANDS:
        return _handle_subcommand(argv_list)

    if not argv_list or argv_list[0] in {"-h", "--help"}:
        parser = build_parser()
        parser.print_help()
        print()
        print("Platform utilities are available as subcommands, for example: python -m ara labs list")
        return 0

    parser = build_parser()
    args = parser.parse_args(argv_list)
    if args.list_models:
        try:
            providers = provider_catalog(load_config(args.config_path).get("llm", {}))
        except (OSError, ValueError) as exc:
            print(f"ARA failed: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(providers, ensure_ascii=False))
        else:
            for provider in providers:
                print(f"{provider['id']}  [{provider['key_env']}]  {', '.join(provider['models'])}")
        return 0
    topic = _resolve_topic(parser, args)
    _configure_logging(args.log_level)

    try:
        cfg = load_config(args.config_path)
        if args.output_dir is not None:
            cfg["output"]["projects_dir"] = str(args.output_dir.expanduser().resolve())
        if args.require_docker and cfg.get("execution", {}).get("backend") != "docker":
            raise ValueError("This workflow requires execution.backend: docker.")
        configure_api_model(cfg, args.provider, args.model)
        _apply_runtime_overrides(parser, cfg, args)
        project_name = validate_pipeline_request(
            cfg,
            topic,
            args.project_name,
            start_from=args.start_from,
            stop_after=args.stop_after,
        )
        orchestrator = Orchestrator(cfg, project_name, config_path=args.config_path)
        resume = {"resume_from_run": args.resume_run} if args.resume_run else {}
        if args.run_id:
            resume["run_id"] = args.run_id
        results = orchestrator.run(topic, start_from=args.start_from, stop_after=args.stop_after, **resume)
    except Exception as exc:
        if args.json:
            print(json.dumps({"state": "error", "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ARA failed: {exc}", file=sys.stderr)
        return 1

    summary = _build_summary(
        cfg,
        project_name,
        topic,
        results,
        args.start_from,
        args.stop_after,
    )
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(f"Project: {summary['project_name']}")
        print(f"State: {summary['state']}")
        print(f"Root: {summary['project_root']}")
    return 0 if summary["state"] != "error" else 1


if __name__ == "__main__":
    raise SystemExit(main())
