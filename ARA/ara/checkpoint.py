"""Per-run stage receipts and validation of committed research artifacts."""

from pathlib import Path
import re
import shutil

from ara.shared_fs import ProjectFS, file_digest
from ara.tools.sandbox import docker_image_id


STAGE_ARTIFACTS = {
    "ideation": ("proposal_path", "metadata_path", "portfolio_path"),
    "planning": ("plan_path",),
    "experiment": ("plan_path", "summary_path", "execution_report_path"),
    "analysis_report": ("tex_path", "pdf_path", "metadata_path"),
    # Revision intentionally updates the draft manuscript in place.
    "writing": ("blueprint_path", "author_profile_path"),
    "revision": (),
    "submission": ("submission_plan_path", "submission_report_path", "adapted_main_tex_path"),
}


def run_path(run_id: str, name: str = "") -> str:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", run_id):
        raise ValueError("Invalid run ID.")
    return f".ara-runs/{run_id}/{name}".rstrip("/")


def accepts_task_receipt(receipt, status) -> bool:
    if not isinstance(receipt, dict):
        return False
    if receipt.get("version") == 2:
        return receipt.get("returncode") == 0
    return (
        receipt.get("version") == 1 and isinstance(status, dict)
        and status.get("status") == "success" and status.get("returncode") == 0
        and not status.get("recovered_from_results")
    )


def stage_file_paths(project: ProjectFS, stage: str, result: dict) -> list[Path]:
    paths = [Path(result[key]) for key in STAGE_ARTIFACTS.get(stage, ()) if result.get(key)]
    if stage == "experiment":
        for task_id in result.get("completed_tasks", []):
            receipt_path = project.exp_dir / ".ara-cache" / f"{task_id}.json"
            receipt = project.read_json(receipt_path.relative_to(project.root).as_posix())
            status = None
            if receipt.get("version") == 1:
                status = project.read_json(f"exp/{task_id}/status.json")
            if not accepts_task_receipt(receipt, status):
                raise ValueError(f"Uncommitted experiment task: {task_id}")
            paths.append(receipt_path)
            paths.extend(project.exp_dir / task_id / item for item in receipt["artifacts"])
    if stage == "writing" and result.get("tex_path"):
        paths.append(Path(result["tex_path"]))
    if stage == "revision":
        manuscript = project.writing_dir / "paper" / "main.tex"
        if manuscript.is_file():
            paths.append(manuscript)
    return paths


def stage_receipt(project: ProjectFS, stage: str, result: dict) -> dict:
    root = project.root.resolve()
    artifacts = {}
    for path in stage_file_paths(project, stage, result):
        resolved = path.resolve()
        if not path.is_absolute() and not resolved.is_relative_to(root):
            resolved = (root / path).resolve()
        if not resolved.is_relative_to(root) or not resolved.is_file() or resolved.stat().st_size == 0:
            raise ValueError(f"Unusable {stage} artifact: {path}")
        name = resolved.relative_to(root).as_posix()
        mutable_draft = stage == "writing" and name == "writing/paper/main.tex"
        artifacts[name] = "present" if mutable_draft else file_digest(resolved)
    inputs = {}
    if stage == "experiment":
        for task_id in result.get("completed_tasks", []):
            receipt = project.read_json(f"exp/.ara-cache/{task_id}.json")
            for name in receipt.get("inputs", {}):
                path = (root / name).resolve()
                if not path.is_relative_to(root) or not path.is_file():
                    raise ValueError(f"Unusable experiment input: {name}")
                inputs[name] = file_digest(path)
    return {"result": result, "artifacts": artifacts, "inputs": inputs}


def save_stage_receipt(project: ProjectFS, run_id: str, stage: str, receipt: dict) -> None:
    root = project.root
    archive = root / run_path(run_id, f"artifacts/{stage}")
    for name, digest in receipt["artifacts"].items():
        target = archive / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
        if digest != "present" and file_digest(target) != digest:
            raise ValueError(f"Artifact changed while checkpointing: {name}")
    project.write_json(run_path(run_id, f"stages/{stage}.json"), receipt)


def reusable_receipts(
    project: ProjectFS, run_id: str, stages: list[str], *, expected_docker_image: str | None = None,
) -> dict[str, dict]:
    receipts = {}
    for stage in stages:
        try:
            receipt = project.read_json(run_path(run_id, f"stages/{stage}.json"))
            result = receipt["result"]
            if stage == "experiment" and isinstance(result, dict):
                image = result.get("docker_image")
                if expected_docker_image and (not image or image.get("tag") != expected_docker_image):
                    break
                if image and docker_image_id(image["tag"]) != image["id"]:
                    break
            # Rebuild the manifest so a truncated or edited receipt cannot hide an artifact.
            if not isinstance(result, dict) or receipt != stage_receipt(project, stage, result):
                break
        except (KeyError, OSError, TypeError, ValueError):
            break
        receipts[stage] = receipt
    return receipts
