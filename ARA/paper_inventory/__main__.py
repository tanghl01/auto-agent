"""Command line entry point for the ARA paper inventory."""

from __future__ import annotations

import argparse
import json
import os

from paper_inventory.inventory import (
    build_inventory,
    default_config_path,
    default_output_path,
    default_repo_root,
    load_config,
    write_inventory,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m paper_inventory",
        description="Inventory papers across the current ARA repository.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan = subparsers.add_parser("scan", help="Scan the repository and write a JSON snapshot.")
    _common_arguments(scan)
    scan.add_argument(
        "--output",
        default=str(default_output_path()),
        help="Snapshot path (default: paper_inventory/data/inventory.json).",
    )
    scan.add_argument("--stdout", action="store_true", help="Also print the complete JSON payload.")

    zenodo = subparsers.add_parser(
        "zenodo",
        help="Plan or perform an explicitly confirmed Zenodo support-material deposit.",
    )
    zenodo_commands = zenodo.add_subparsers(dest="zenodo_command", required=True)

    plan = zenodo_commands.add_parser("plan", help="Validate metadata and files without using an account.")
    _zenodo_paper_arguments(plan, include_files=True)

    create = zenodo_commands.add_parser("create-draft", help="Create a reversible Zenodo draft and upload files.")
    _zenodo_paper_arguments(create, include_files=True)
    create.add_argument("--confirm-production", action="store_true")

    new_version = zenodo_commands.add_parser("new-version", help="Create and populate a new version draft.")
    _zenodo_paper_arguments(new_version, include_files=True)
    new_version.add_argument(
        "--deposition-id",
        required=True,
        help="Must match this paper's registered published deposition/record ID.",
    )
    new_version.add_argument("--confirm-production", action="store_true")

    publish = zenodo_commands.add_parser("publish", help="Irreversibly publish an existing Zenodo draft.")
    _zenodo_paper_arguments(publish, include_files=False)
    publish.add_argument(
        "--deposition-id",
        required=True,
        help="Must match this paper's registered draft deposition ID.",
    )
    publish.add_argument(
        "--confirm-paper-id",
        required=True,
        help="Must exactly match --paper-id before the irreversible publish action is allowed.",
    )
    publish.add_argument("--confirm-production", action="store_true")

    return parser


def _common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", default=str(default_repo_root()), help="ARA repository root.")
    parser.add_argument("--config", default=str(default_config_path()), help="Manual inventory JSON config.")


def _zenodo_paper_arguments(parser: argparse.ArgumentParser, *, include_files: bool) -> None:
    _common_arguments(parser)
    parser.add_argument("--paper-id", required=True, help="Stable internal ARA paper ID.")
    parser.add_argument(
        "--environment",
        choices=("sandbox", "production"),
        default=None,
        help="Defaults to the paper policy, ZENODO_ENVIRONMENT, or sandbox.",
    )
    if include_files:
        parser.add_argument(
            "--file",
            action="append",
            default=[],
            help="Support-package file; repeat for multiple files. Configured package_files are also included.",
        )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "scan":
        config = load_config(args.config)
        payload = build_inventory(args.root, config=config)
        output = write_inventory(payload, args.output)
        summary = payload["summary"]
        print(
            f"Scanned {summary['total']} papers; "
            f"{summary['needs_attention']} need attention. Snapshot: {output}"
        )
        if args.stdout:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    if args.command == "zenodo":
        return _run_zenodo(args)
    return 2


def _run_zenodo(args: argparse.Namespace) -> int:
    from paper_inventory.zenodo import (
        ZenodoClient,
        ZenodoError,
        build_deposit_plan,
        create_draft_with_files,
        create_version_with_files,
        find_paper_record,
        publication_registration,
        require_registered_deposition,
        token_from_environment,
    )

    try:
        record = find_paper_record(args.paper_id, repo_root=args.root, config_path=args.config)
        configured_environment = record.get("support", {}).get("publication", {}).get("zenodo", {}).get("environment")
        environment = args.environment or os.environ.get("ZENODO_ENVIRONMENT") or configured_environment or "sandbox"
        if args.zenodo_command == "plan":
            result = build_deposit_plan(record, args.file, environment=environment, repo_root=args.root)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["ready"] else 1

        if environment == "production" and not args.confirm_production:
            raise ZenodoError("Production access requires --confirm-production; test the workflow in sandbox first.")
        if args.zenodo_command == "new-version":
            require_registered_deposition(
                record,
                args.deposition_id,
                environment=environment,
                operation="new-version",
            )
        elif args.zenodo_command == "publish":
            if args.confirm_paper_id != args.paper_id:
                raise ZenodoError("--confirm-paper-id must exactly match --paper-id.")
            require_registered_deposition(
                record,
                args.deposition_id,
                environment=environment,
                operation="publish",
            )
        token = token_from_environment(environment)
        if args.zenodo_command == "create-draft":
            result = create_draft_with_files(
                record,
                args.file,
                environment=environment,
                token=token,
                repo_root=args.root,
            )
        elif args.zenodo_command == "new-version":
            result = create_version_with_files(
                record,
                args.deposition_id,
                args.file,
                environment=environment,
                token=token,
                repo_root=args.root,
            )
        elif args.zenodo_command == "publish":
            with ZenodoClient(environment, token) as client:
                draft = client.get_deposition(args.deposition_id)
                if draft.get("submitted") is True:
                    raise ZenodoError("The selected deposition is already published.")
                response = client.publish(args.deposition_id)
            result = {
                "published": response,
                "config_registration": publication_registration(record, response, environment),
            }
        else:
            raise ZenodoError(f"Unsupported Zenodo command: {args.zenodo_command}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except ZenodoError as exc:
        print(f"Zenodo error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
