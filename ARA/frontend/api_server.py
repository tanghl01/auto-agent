#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import base64
from binascii import Error as InvalidBase64
from hmac import compare_digest
from ipaddress import ip_address
import json
import os
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from ara.api_providers import api_model_selection, configure_api_model, provider_catalog
from ara.config import load_config, resolve_execution_python
from ara.orchestrator import validate_pipeline_request
from frontend.task_store import TaskStore

ARA_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = Path(__file__).resolve().parent / 'dist'
DEFAULT_CONFIG_PATH = str(Path(os.environ.get('ARA_CONFIG_PATH', ARA_ROOT / 'config.yaml')).resolve())
PAPER_INVENTORY_PATH = ARA_ROOT / 'paper_inventory' / 'data' / 'inventory.json'

SUBMISSION_STATUS_LABELS = {
    'untracked': '未建立投稿台账',
    'unverified': '待核实',
    'drafting': '尚未投稿',
    'ready_to_submit': '可投稿',
    'submitted': '已投稿',
    'under_review': '审稿中',
    'pending_editor_decision': '等待编辑决定',
    'major_revision': '大修',
    'minor_revision': '小修',
    'rejected': '已拒稿（可改投）',
    'accepted': '已接收',
    'published': '已发表',
    'on_hold': '暂停投稿',
    'withdrawn': '已撤稿（可改投）',
    'abandoned': '放弃投稿',
}
SUBMISSION_PROGRESS = {
    'untracked': 0,
    'unverified': 0,
    'drafting': 0,
    'ready_to_submit': 10,
    'submitted': 25,
    'under_review': 40,
    'pending_editor_decision': 50,
    'major_revision': 60,
    'minor_revision': 75,
    'rejected': 20,
    'on_hold': 10,
    'withdrawn': 20,
    'accepted': 100,
    'published': 100,
    'abandoned': 100,
}
TERMINAL_SUBMISSION_STATUSES = {'accepted', 'published', 'abandoned'}
POST_SUBMISSION_STATUSES = {
    'submitted',
    'under_review',
    'pending_editor_decision',
    'major_revision',
    'minor_revision',
    'rejected',
    'accepted',
    'published',
    'withdrawn',
    'abandoned',
}
SUBMISSION_SCREENING_LABELS = {
    'retain_candidate': '保留投稿机会',
    'abandon': '放弃投稿',
}

_paper_inventory_lock = threading.Lock()
_paper_inventory_mtime_ns: int | None = None
_paper_inventory_by_root: dict[str, dict[str, Any]] = {}
_paper_inventory_records: list[dict[str, Any]] = []

API_HOST = os.getenv("ARA_API_HOST", "127.0.0.1")
ACCESS_TOKEN = os.getenv("ARA_ACCESS_TOKEN", "")
TRUSTED_HOSTS = ["127.0.0.1", "localhost"]
TRUSTED_HOSTS.extend(host.strip() for host in os.getenv("ARA_ALLOWED_HOSTS", "").split(",") if host.strip())
ALLOWED_ORIGINS = [origin.strip() for origin in os.getenv("ARA_ALLOWED_ORIGINS", "").split(",") if origin.strip()]
ALLOWED_CONFIGS = {
    DEFAULT_CONFIG_PATH,
    *(str(Path(path).resolve()) for path in os.getenv("ARA_ALLOWED_CONFIGS", "").split(os.pathsep) if path),
}
if "*" in TRUSTED_HOSTS or "*" in ALLOWED_ORIGINS:
    raise RuntimeError("Set explicit dashboard hosts and origins.")
if API_HOST not in {"127.0.0.1", "localhost"} and not (
    ACCESS_TOKEN and os.getenv("ARA_ALLOWED_HOSTS", "").strip()
):
    raise RuntimeError("Non-loopback access requires ARA_ACCESS_TOKEN and ARA_ALLOWED_HOSTS.")

app = FastAPI(title='ARA Frontend API')
app.add_middleware(TrustedHostMiddleware, allowed_hosts=TRUSTED_HOSTS, www_redirect=False)
if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
task_store = TaskStore(Path(os.getenv("ARA_RUNTIME_DIR", ARA_ROOT / ".ara-runtime")).resolve())


def _authorized(headers) -> bool:
    if not ACCESS_TOKEN:
        return True
    scheme, _, value = headers.get("authorization", "").partition(" ")
    if scheme.lower() == "basic":
        try:
            username, _, value = base64.b64decode(value, validate=True).decode("utf-8").partition(":")
        except (InvalidBase64, UnicodeError):
            return False
        if username != "ara":
            return False
    elif scheme.lower() != "bearer":
        return False
    return compare_digest(value.encode("utf-8"), ACCESS_TOKEN.encode("utf-8"))


def _allowed_origin(headers) -> bool:
    origin = headers.get("origin")
    host = headers.get("host", "")
    return not origin or origin in (f"http://{host}", f"https://{host}") or origin in ALLOWED_ORIGINS


def _allowed_client(client) -> bool:
    if ACCESS_TOKEN:
        return True
    try:
        return client is not None and ip_address(client.host).is_loopback
    except ValueError:
        return False


@app.middleware("http")
async def dashboard_access(request, call_next):
    if not _allowed_client(request.client):
        return JSONResponse({"detail": "External access requires an access token."}, status_code=403)
    if not _allowed_origin(request.headers):
        return JSONResponse({"detail": "Untrusted request origin."}, status_code=403)
    if request.method == "OPTIONS" and request.headers.get("origin") in ALLOWED_ORIGINS:
        return await call_next(request)
    if not _authorized(request.headers):
        return JSONResponse(
            {"detail": "Authentication required."},
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="ARA"'},
        )
    return await call_next(request)


async def _accept_dashboard_socket(websocket: WebSocket) -> bool:
    if not (
        _allowed_client(websocket.client) and _authorized(websocket.headers) and _allowed_origin(websocket.headers)
    ):
        await websocket.close(code=1008)
        return False
    await websocket.accept()
    return True
_stage_order = ['ideation', 'planning', 'experiment', 'analysis_report', 'writing', 'revision', 'submission']


class RunRequest(BaseModel):
    topic: str
    project_name: str | None = None
    start_from: str = 'ideation'
    stop_after: str | None = None
    config: str | None = None
    model_provider: str | None = None
    model_id: str | None = None


def _now() -> str:
    return datetime.now().isoformat(timespec='seconds')


def _safe_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return None


def _load_paper_inventory_by_root() -> dict[str, dict[str, Any]]:
    """Load the generated paper inventory once per file revision.

    Both canonical paper roots and their related upstream project roots point
    to the same record so a project can inherit submission tracking from its
    canonical submission copy.
    """
    global _paper_inventory_mtime_ns, _paper_inventory_by_root, _paper_inventory_records
    try:
        mtime_ns = PAPER_INVENTORY_PATH.stat().st_mtime_ns
    except OSError:
        return {}
    with _paper_inventory_lock:
        if _paper_inventory_mtime_ns == mtime_ns:
            return _paper_inventory_by_root
        payload = _safe_json(PAPER_INVENTORY_PATH)
        records: dict[str, dict[str, Any]] = {}
        registered_papers: list[dict[str, Any]] = []
        papers = payload.get('papers', []) if isinstance(payload, dict) else []
        if isinstance(papers, list):
            for paper in papers:
                if not isinstance(paper, dict):
                    continue
                registered_papers.append(paper)
                roots = [paper.get('root_path')]
                related_roots = paper.get('related_roots', [])
                if isinstance(related_roots, list):
                    roots.extend(related_roots)
                for root in roots:
                    if isinstance(root, str) and root:
                        records[root] = paper
        _paper_inventory_mtime_ns = mtime_ns
        _paper_inventory_by_root = records
        _paper_inventory_records = registered_papers
        return _paper_inventory_by_root


def _load_paper_inventory_records() -> list[dict[str, Any]]:
    _load_paper_inventory_by_root()
    return _paper_inventory_records


def _paper_record_by_identifier(identifier: str) -> dict[str, Any] | None:
    for record in _load_paper_inventory_records():
        metadata = record.get('metadata') if isinstance(record.get('metadata'), dict) else {}
        candidates = {
            str(record.get('id') or ''),
            str(record.get('root_path') or '').rsplit('/', 1)[-1],
            str(metadata.get('project_name') or ''),
        }
        if identifier in candidates:
            return record
    return None


def _record_root(record: dict[str, Any]) -> Path:
    root_path = str(record.get('root_path') or '')
    candidate = (ARA_ROOT / root_path).resolve()
    try:
        candidate.relative_to(ARA_ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f'Paper root escapes repository: {root_path}') from exc
    return candidate


def _pipeline_root_for_record(record: dict[str, Any]) -> Path:
    root = _record_root(record)
    if str(record.get('root_path') or '').startswith('projects/'):
        return root
    related_roots = record.get('related_roots', [])
    if isinstance(related_roots, list):
        for related in related_roots:
            if not isinstance(related, str) or not related.startswith('projects/'):
                continue
            candidate = (ARA_ROOT / related).resolve()
            if candidate.is_dir():
                return candidate
    return root


def _build_paper_tracking(record: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(record, dict):
        return {
            'tracked': False,
            'status': 'untracked',
            'status_label': SUBMISSION_STATUS_LABELS['untracked'],
            'progress': 0,
            'terminal': False,
            'terminal_outcome': None,
            'paper_id': None,
            'paper_title': None,
            'authors': [],
            'author_people': [],
            'author_affiliations': [],
            'author_funding': [],
            'authors_source': None,
            'authors_status': 'source_unavailable',
            'authors_defaulted': False,
            'root_path': None,
            'target_journal': None,
            'journal': None,
            'submitted_by': None,
            'submitted_by_source': None,
            'submitted_at': None,
            'manuscript_id': None,
            'current_round': None,
            'decision_at': None,
            'rounds': [],
            'version': None,
            'self_score': None,
            'self_score_scale': None,
            'support_score': None,
            'support_publication': {
                'mode': None,
                'mode_label': '未规划',
                'status': None,
                'status_label': '未规划',
                'requires_github': False,
                'package_files': [],
                'zenodo': {},
                'github': {},
            },
            'needs_attention': [],
            'source': None,
            'project_name': None,
            'created_at': None,
            'domain': None,
            'subdomain': None,
            'title_history': [],
            'review_file': None,
            'status_updated_at': None,
            'quality_gate_status': None,
            'quality_gate_score': None,
            'quality_gate_decision': None,
            'quality_gate_revision_rounds': None,
            'quality_gate_max_revision_rounds': None,
            'screening_disposition': None,
            'screening_label': None,
            'screening_reason_codes': [],
            'screening_rationale': None,
            'screening_compute_class': None,
            'screening_open_data_basis': None,
            'screening_next_evidence': None,
            'screening_reviewed_at': None,
            'research_records': {},
        }

    submission = record.get('submission') if isinstance(record.get('submission'), dict) else {}
    target_journal = record.get('target_journal') if isinstance(record.get('target_journal'), dict) else {}
    manuscript = record.get('manuscript') if isinstance(record.get('manuscript'), dict) else {}
    version = manuscript.get('version') if isinstance(manuscript.get('version'), dict) else {}
    self_review = record.get('self_review') if isinstance(record.get('self_review'), dict) else {}
    support = record.get('support') if isinstance(record.get('support'), dict) else {}
    raw_support_publication = support.get('publication') if isinstance(support.get('publication'), dict) else {}
    support_publication = {
        'mode': raw_support_publication.get('mode'),
        'mode_label': raw_support_publication.get('mode_label') or '未规划',
        'mode_source': raw_support_publication.get('mode_source'),
        'status': raw_support_publication.get('status'),
        'status_label': raw_support_publication.get('status_label') or '未规划',
        'status_source': raw_support_publication.get('status_source'),
        'requires_github': bool(raw_support_publication.get('requires_github')),
        'package_files': raw_support_publication.get('package_files') if isinstance(raw_support_publication.get('package_files'), list) else [],
        'zenodo': raw_support_publication.get('zenodo') if isinstance(raw_support_publication.get('zenodo'), dict) else {},
        'github': raw_support_publication.get('github') if isinstance(raw_support_publication.get('github'), dict) else {},
    }
    metadata = record.get('metadata') if isinstance(record.get('metadata'), dict) else {}
    authors = record.get('authors') if isinstance(record.get('authors'), dict) else {}
    research_records = record.get('research_records') if isinstance(record.get('research_records'), dict) else {}
    llm_revision = record.get('llm_revision') if isinstance(record.get('llm_revision'), dict) else {}
    screening = record.get('submission_screening') if isinstance(record.get('submission_screening'), dict) else {}
    rounds = submission.get('rounds', [])
    if not isinstance(rounds, list):
        rounds = []
    status = str(submission.get('status') or 'unverified')
    if status not in SUBMISSION_STATUS_LABELS:
        status = 'unverified'
    terminal = status in TERMINAL_SUBMISSION_STATUSES
    terminal_outcome = 'accepted' if status in {'accepted', 'published'} else 'abandoned' if status == 'abandoned' else None
    needs_attention = record.get('needs_attention', [])
    if not isinstance(needs_attention, list):
        needs_attention = []
    quality_gate_status = str(llm_revision.get('status') or '') or None
    screening_disposition = str(screening.get('disposition') or '') or None
    if status in POST_SUBMISSION_STATUSES:
        status_label = SUBMISSION_STATUS_LABELS[status]
    elif screening_disposition == 'retain_candidate':
        status_label = SUBMISSION_SCREENING_LABELS[screening_disposition]
    elif quality_gate_status == 'frozen':
        status_label = '冻结'
    else:
        status_label = SUBMISSION_STATUS_LABELS[status]
    screening_reason_codes = screening.get('reason_codes', [])
    if not isinstance(screening_reason_codes, list):
        screening_reason_codes = []
    return {
        'tracked': True,
        'status': status,
        'status_label': status_label,
        'progress': SUBMISSION_PROGRESS[status],
        'terminal': terminal,
        'terminal_outcome': terminal_outcome,
        'paper_id': record.get('id'),
        'paper_title': record.get('title'),
        'authors': authors.get('names') if isinstance(authors.get('names'), list) else [],
        'author_people': authors.get('people') if isinstance(authors.get('people'), list) else [],
        'author_affiliations': authors.get('affiliations') if isinstance(authors.get('affiliations'), list) else [],
        'author_funding': authors.get('funding') if isinstance(authors.get('funding'), list) else [],
        'authors_source': authors.get('source'),
        'authors_status': authors.get('status') or 'source_unavailable',
        'authors_defaulted': bool(authors.get('defaulted')),
        'root_path': record.get('root_path'),
        'target_journal': target_journal.get('name'),
        'journal': submission.get('journal'),
        'submitted_by': submission.get('submitted_by'),
        'submitted_by_source': submission.get('submitted_by_source'),
        'submitted_at': submission.get('submitted_at'),
        'manuscript_id': submission.get('manuscript_id'),
        'current_round': submission.get('current_round'),
        'decision_at': submission.get('decision_at'),
        'rounds': rounds,
        'version': version.get('label'),
        'self_score': self_review.get('score'),
        'self_score_scale': self_review.get('scale'),
        'support_score': support.get('score'),
        'support_publication': support_publication,
        'needs_attention': needs_attention,
        'source': submission.get('source'),
        'project_name': metadata.get('project_name'),
        'created_at': metadata.get('created_at'),
        'domain': metadata.get('domain'),
        'subdomain': metadata.get('subdomain'),
        'title_history': metadata.get('title_history') if isinstance(metadata.get('title_history'), list) else [],
        'review_file': metadata.get('review_file'),
        'status_updated_at': metadata.get('status_updated_at'),
        'quality_gate_status': quality_gate_status,
        'quality_gate_score': llm_revision.get('score'),
        'quality_gate_decision': llm_revision.get('decision'),
        'quality_gate_revision_rounds': llm_revision.get('revision_rounds_completed'),
        'quality_gate_max_revision_rounds': llm_revision.get('max_revision_rounds'),
        'screening_disposition': screening_disposition,
        'screening_label': SUBMISSION_SCREENING_LABELS.get(screening_disposition),
        'screening_reason_codes': screening_reason_codes,
        'screening_rationale': screening.get('rationale'),
        'screening_compute_class': screening.get('compute_class'),
        'screening_open_data_basis': screening.get('open_data_basis'),
        'screening_next_evidence': screening.get('next_evidence'),
        'screening_reviewed_at': screening.get('reviewed_at'),
        'research_records': research_records,
    }


def _safe_jsonl(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except Exception:
        return []
    if limit is not None and limit >= 0:
        lines = lines[-limit:]
    payloads: list[dict[str, Any]] = []
    for line in lines:
        if not line.strip():
            continue
        try:
            loaded = json.loads(line)
        except Exception:
            payloads.append({'event': 'unparseable_line', 'message': line[:500]})
            continue
        if isinstance(loaded, dict):
            payloads.append(loaded)
        else:
            payloads.append({'event': 'non_object_payload', 'value': loaded})
    return payloads


def _load_runtime_config(config_path: str | None = None) -> tuple[dict[str, Any], str]:
    resolved = str(Path(config_path or DEFAULT_CONFIG_PATH).resolve())
    return load_config(resolved), resolved


def _projects_dir_for_config(config_path: str | None = None) -> Path:
    cfg, _ = _load_runtime_config(config_path)
    return Path(cfg['output']['projects_dir']).resolve()


PROJECTS_DIR = _projects_dir_for_config()


def _project_dir(project_name: str, config_path: str | None = None) -> Path:
    return _projects_dir_for_config(config_path) / project_name


def _stage_progress(stage: str) -> int:
    if stage == 'completed':
        return 100
    if stage not in _stage_order:
        return 0
    return int((_stage_order.index(stage) / len(_stage_order)) * 100)


def _progress_from_pipeline_status(pipeline_status: dict[str, Any] | None) -> int:
    if not isinstance(pipeline_status, dict):
        return 0
    if pipeline_status.get('state') == 'completed':
        return 100
    current_stage = str(pipeline_status.get('current_stage') or '')
    if current_stage not in _stage_order:
        return 0
    stage_progress = _stage_progress(current_stage)
    stage_payload = pipeline_status.get('stages', {}).get(current_stage, {})
    if isinstance(stage_payload, dict) and stage_payload.get('state') == 'completed':
        return min(99, stage_progress + int(100 / len(_stage_order)))
    return stage_progress


def _infer_stage(
    project_dir: Path,
    pipeline_results: dict[str, Any] | None,
    pipeline_status: dict[str, Any] | None = None,
) -> str:
    if isinstance(pipeline_status, dict):
        state = str(pipeline_status.get('state') or '')
        current_stage = str(pipeline_status.get('current_stage') or '')
        if state == 'completed':
            return 'completed'
        if current_stage in _stage_order:
            return current_stage
    if pipeline_results:
        for stage in ['submission', 'revision', 'writing', 'analysis_report', 'experiment', 'planning', 'ideation']:
            if stage in pipeline_results:
                result = pipeline_results.get(stage) or {}
                if result.get('status') == 'error':
                    return stage
                if stage == 'submission':
                    return 'completed'
                return stage
    if (project_dir / 'writing' / 'paper' / 'main.pdf').exists():
        return 'writing'
    if (project_dir / 'exp').exists() and any(p.is_dir() for p in (project_dir / 'exp').iterdir()):
        return 'experiment'
    if (project_dir / 'idea' / 'proposal.md').exists():
        return 'ideation'
    return 'unknown'


def _count_references(project_dir: Path) -> int:
    bib = project_dir / 'writing' / 'paper' / 'references.bib'
    if not bib.exists():
        return 0
    try:
        return sum(1 for line in bib.read_text(encoding='utf-8').splitlines() if line.lstrip().startswith('@'))
    except Exception:
        return 0


def _latest_mtime(project_dir: Path) -> str | None:
    latest = 0.0
    for path in project_dir.rglob('*'):
        try:
            latest = max(latest, path.stat().st_mtime)
        except OSError:
            continue
    if latest == 0.0:
        return None
    return datetime.fromtimestamp(latest).isoformat(timespec='seconds')


def _project_relative_path(project_dir: Path, path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return path.resolve().relative_to(project_dir.resolve()).as_posix()
    except Exception:
        return None


def _count_value(value: Any) -> int | None:
    if isinstance(value, list):
        return len(value)
    if isinstance(value, int):
        return value
    return None


def _resolve_project_file_reference(project_dir: Path, reference: Any) -> Path | None:
    if not isinstance(reference, str) or not reference.strip():
        return None
    candidate = Path(reference.strip())
    if not candidate.is_absolute():
        candidate = (project_dir / candidate).resolve()
    else:
        candidate = candidate.resolve()
    try:
        candidate.relative_to(project_dir.resolve())
    except ValueError:
        return None
    return candidate


def _first_existing_project_path(project_dir: Path, *references: Any) -> Path | None:
    for reference in references:
        candidate = _resolve_project_file_reference(project_dir, reference)
        if candidate and candidate.exists():
            return candidate
    return None


def _build_experiment_insights(project_dir: Path, pipeline_results: dict[str, Any] | None = None) -> dict[str, Any] | None:
    status_path = project_dir / 'exp' / 'status.json'
    status_payload = _safe_json(status_path) if status_path.exists() else None
    experiment_result = pipeline_results.get('experiment') if isinstance(pipeline_results, dict) else None
    report_path = _first_existing_project_path(
        project_dir,
        status_payload.get('execution_report_path') if isinstance(status_payload, dict) else None,
        experiment_result.get('execution_report_path') if isinstance(experiment_result, dict) else None,
        'exp/execution_report.json',
    )
    report_payload = _safe_json(report_path) if report_path is not None else None
    events_path = _first_existing_project_path(
        project_dir,
        status_payload.get('task_events_path') if isinstance(status_payload, dict) else None,
        experiment_result.get('task_events_path') if isinstance(experiment_result, dict) else None,
        report_payload.get('task_events_path') if isinstance(report_payload, dict) else None,
        'exp/task_events.jsonl',
    )
    recent_events = _safe_jsonl(events_path, limit=80) if events_path is not None else []
    if not isinstance(status_payload, dict) and not isinstance(report_payload, dict) and not recent_events:
        return None
    summary = {
        'state': status_payload.get('state') if isinstance(status_payload, dict) else None,
        'step': status_payload.get('step') if isinstance(status_payload, dict) else None,
        'message': status_payload.get('message') if isinstance(status_payload, dict) else None,
        'task_count': (
            report_payload.get('task_count')
            if isinstance(report_payload, dict)
            else status_payload.get('task_count')
            if isinstance(status_payload, dict)
            else None
        ),
        'completed_task_count': (
            report_payload.get('completed_task_count')
            if isinstance(report_payload, dict)
            else _count_value(status_payload.get('completed_tasks'))
            if isinstance(status_payload, dict)
            else None
        ),
        'failed_task_count': (
            report_payload.get('failed_task_count')
            if isinstance(report_payload, dict)
            else _count_value(status_payload.get('failed_tasks'))
            if isinstance(status_payload, dict)
            else None
        ),
        'reused_task_count': (
            report_payload.get('reused_task_count')
            if isinstance(report_payload, dict)
            else _count_value(status_payload.get('reused_tasks'))
            if isinstance(status_payload, dict)
            else None
        ),
        'execution_report_path': _project_relative_path(project_dir, report_path),
        'task_events_path': _project_relative_path(project_dir, events_path),
        'updated_at': status_payload.get('updated_at') if isinstance(status_payload, dict) else None,
    }
    return {
        'status': status_payload if isinstance(status_payload, dict) else None,
        'report': report_payload if isinstance(report_payload, dict) else None,
        'summary': summary,
        'recent_events': recent_events,
        'execution_report_path': _project_relative_path(project_dir, report_path),
        'task_events_path': _project_relative_path(project_dir, events_path),
    }


def _collect_repair_round_insights(project_dir: Path) -> list[dict[str, Any]]:
    revisions_dir = project_dir / 'writing' / 'revisions'
    if not revisions_dir.exists():
        return []
    rounds: list[dict[str, Any]] = []
    for round_dir in sorted((path for path in revisions_dir.iterdir() if path.is_dir() and path.name.startswith('round_')), key=lambda p: p.name):
        validation_path = round_dir / 'repair_validation.json'
        result_path = round_dir / 'repair_result.json'
        budget_paths = sorted(round_dir.glob('budget_guardrail*.json'))
        validation = _safe_json(validation_path) if validation_path.exists() else None
        result = _safe_json(result_path) if result_path.exists() else None
        budget = _safe_json(budget_paths[-1]) if budget_paths else None
        task_events_path = _first_existing_project_path(
            project_dir,
            validation.get('task_events_path') if isinstance(validation, dict) else None,
            result.get('task_events_path') if isinstance(result, dict) else None,
        )
        execution_report_path = _first_existing_project_path(
            project_dir,
            validation.get('execution_report_path') if isinstance(validation, dict) else None,
            result.get('execution_report_path') if isinstance(result, dict) else None,
        )
        recent_events = _safe_jsonl(task_events_path, limit=40) if task_events_path is not None else []
        if not any(isinstance(payload, dict) for payload in (validation, result, budget)) and not recent_events:
            continue
        rounds.append({
            'round': round_dir.name,
            'validation': validation if isinstance(validation, dict) else None,
            'result': result if isinstance(result, dict) else None,
            'budget': budget if isinstance(budget, dict) else None,
            'execution_report_path': _project_relative_path(project_dir, execution_report_path),
            'task_events_path': _project_relative_path(project_dir, task_events_path),
            'recent_events': recent_events,
        })
    return rounds


def _build_project_insights(project_dir: Path) -> dict[str, Any]:
    pipeline_status = _safe_json(project_dir / 'pipeline_status.json') or {}
    pipeline_results = _safe_json(project_dir / 'pipeline_results.json') or {}
    pipeline_events = _safe_jsonl(project_dir / 'pipeline_events.jsonl', limit=80)
    return {
        'pipeline_status': pipeline_status if isinstance(pipeline_status, dict) else {},
        'pipeline_events': pipeline_events,
        'experiment': _build_experiment_insights(
            project_dir,
            pipeline_results if isinstance(pipeline_results, dict) else None,
        ),
        'repair_rounds': _collect_repair_round_insights(project_dir),
    }


def get_project_status(
    project_dir: Path,
    paper_records: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pipeline_path = project_dir / 'pipeline_results.json'
    pipeline_results = _safe_json(pipeline_path) if pipeline_path.exists() else None
    pipeline_status_path = project_dir / 'pipeline_status.json'
    pipeline_status = _safe_json(pipeline_status_path) if pipeline_status_path.exists() else None
    pipeline_run_path = project_dir / 'pipeline_run.json'
    pipeline_run = _safe_json(pipeline_run_path) if pipeline_run_path.exists() else None
    history_path = project_dir / 'writing' / 'revisions' / 'history.json'
    history = _safe_json(history_path) if history_path.exists() else None
    pdf_path = project_dir / 'writing' / 'paper' / 'main.pdf'
    proposal_path = project_dir / 'idea' / 'proposal.md'
    blueprint_path = project_dir / 'writing' / 'PAPER_BLUEPRINT.md'
    current_stage = _infer_stage(project_dir, pipeline_results, pipeline_status)
    progress = _progress_from_pipeline_status(pipeline_status)
    if progress == 0:
        progress = 100 if current_stage == 'completed' else _stage_progress(current_stage)
    revision = None
    if isinstance(pipeline_results, dict) and isinstance(pipeline_results.get('revision'), dict):
        revision = pipeline_results['revision']
    elif isinstance(history, dict):
        revision = {
            'rounds': history.get('rounds_completed'),
            'final_score': history.get('final_score'),
            'best_score': history.get('best_score'),
            'best_round': history.get('best_round'),
            'accepted': history.get('accepted'),
        }
    exp_dir = project_dir / 'exp'
    experiment_count = 0
    if exp_dir.exists():
        experiment_count = sum(1 for item in exp_dir.iterdir() if item.is_dir())
    project_path = str(project_dir.relative_to(ARA_ROOT))
    inventory_record = (paper_records or _load_paper_inventory_by_root()).get(project_path)
    return {
        'id': project_dir.name,
        'name': project_dir.name,
        'path': project_path,
        'current_stage': current_stage,
        'progress': progress,
        'pipeline_state': pipeline_status.get('state') if isinstance(pipeline_status, dict) else None,
        'status_message': pipeline_status.get('message') if isinstance(pipeline_status, dict) else None,
        'run_id': pipeline_status.get('run_id') if isinstance(pipeline_status, dict) else None,
        'started_at': (
            pipeline_status.get('run_started_at')
            if isinstance(pipeline_status, dict)
            else pipeline_run.get('started_at')
            if isinstance(pipeline_run, dict)
            else None
        ),
        'completed_at': (
            pipeline_status.get('completed_at')
            if isinstance(pipeline_status, dict)
            else pipeline_run.get('completed_at')
            if isinstance(pipeline_run, dict)
            else None
        ),
        'metrics': {
            'papers': int(pdf_path.exists()),
            'experiments': experiment_count,
            'references': _count_references(project_dir),
        },
        'last_updated': (
            pipeline_status.get('updated_at')
            if isinstance(pipeline_status, dict)
            else pipeline_run.get('updated_at')
            if isinstance(pipeline_run, dict)
            else _latest_mtime(project_dir)
        ),
        'has_pdf': pdf_path.exists(),
        'pdf_path': str(pdf_path.relative_to(project_dir)) if pdf_path.exists() else None,
        'proposal_path': str(proposal_path.relative_to(project_dir)) if proposal_path.exists() else None,
        'blueprint_path': str(blueprint_path.relative_to(project_dir)) if blueprint_path.exists() else None,
        'pipeline_results': pipeline_results or {},
        'revision': revision,
        'paper_tracking': _build_paper_tracking(inventory_record),
    }


def _record_relative_file(record_root: Path, repo_relative: Any) -> str | None:
    if not isinstance(repo_relative, str) or not repo_relative:
        return None
    candidate = (ARA_ROOT / repo_relative).resolve()
    try:
        return candidate.relative_to(record_root.resolve()).as_posix()
    except ValueError:
        return None


def _record_reference_count(record: dict[str, Any], record_root: Path) -> int:
    manuscript = record.get('manuscript') if isinstance(record.get('manuscript'), dict) else {}
    directory = manuscript.get('directory')
    if not isinstance(directory, str):
        return 0
    manuscript_dir = (ARA_ROOT / directory).resolve()
    try:
        manuscript_dir.relative_to(record_root.resolve())
    except ValueError:
        return 0
    for bib in sorted(manuscript_dir.glob('*.bib')):
        try:
            return sum(1 for line in bib.read_text(encoding='utf-8').splitlines() if line.lstrip().startswith('@'))
        except (OSError, UnicodeDecodeError):
            continue
    return 0


def _build_registered_paper_status(
    record: dict[str, Any],
    paper_records: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    record_root = _record_root(record)
    pipeline_root = _pipeline_root_for_record(record)
    base = get_project_status(pipeline_root, paper_records or _load_paper_inventory_by_root())
    metadata = record.get('metadata') if isinstance(record.get('metadata'), dict) else {}
    manuscript = record.get('manuscript') if isinstance(record.get('manuscript'), dict) else {}
    pdf_path = _record_relative_file(record_root, manuscript.get('pdf'))
    source_path = _record_relative_file(record_root, manuscript.get('source'))
    tracking = _build_paper_tracking(record)
    same_root = pipeline_root.resolve() == record_root.resolve()
    base.update({
        'id': str(record.get('id')),
        'name': str(metadata.get('project_name') or record_root.name),
        'paper_id': str(record.get('id')),
        'paper_title': str(record.get('title') or ''),
        'path': str(record.get('root_path') or ''),
        'current_stage': 'completed',
        'progress': 100,
        'pipeline_state': 'completed',
        'status_message': '已形成正式论文源文件和编译 PDF',
        'last_updated': metadata.get('status_updated_at') or base.get('last_updated'),
        'has_pdf': pdf_path is not None,
        'pdf_path': pdf_path,
        'source_path': source_path,
        'proposal_path': base.get('proposal_path') if same_root else None,
        'blueprint_path': base.get('blueprint_path') if same_root else None,
        'paper_tracking': tracking,
    })
    base['metrics'] = {
        'papers': int(pdf_path is not None),
        'experiments': base.get('metrics', {}).get('experiments', 0),
        'references': _record_reference_count(record, record_root),
    }
    return base


def get_all_projects() -> list[dict[str, Any]]:
    paper_records = _load_paper_inventory_by_root()
    projects = [
        _build_registered_paper_status(record, paper_records)
        for record in _load_paper_inventory_records()
    ]
    active = {
        task['project_name']: _snapshot_task(task, log_limit=0)
        for task in task_store.list_recent() if task['status'] in {'queued', 'running'}
    }
    for project in projects:
        task = active.get(project['name'])
        if task:
            project['current_stage'] = task['current_stage']
            project['progress'] = task['progress']
            project['last_updated'] = task['started_at']
            project['pipeline_state'] = task['status']
            project['status_message'] = task.get('status_message') or '论文生成管线正在运行'
    projects.sort(key=lambda project: str(project.get('last_updated') or ''), reverse=True)
    return projects


def _snapshot_task(task: dict[str, Any], log_limit: int = 100) -> dict[str, Any]:
    status = task_store.run_status(task)
    completed = task['status'] == 'completed'
    stage = 'completed' if completed else status.get('current_stage') or task['start_from']
    snap = {
        key: task[key]
        for key in ('task_id', 'status', 'topic', 'project_name', 'project_root', 'started_at',
                    'completed_at', 'error', 'resumed_from')
    }
    snap.update(
        model_provider=task.get('model_provider'),
        model_id=task.get('model_id'),
        current_stage=stage,
        progress=100 if completed else (_progress_from_pipeline_status(status) or _stage_progress(stage)),
        pipeline_state=task['status'] if task['status'] == 'interrupted' else status.get('state'),
        status_message=status.get('message'),
        logs=task_store.logs(task['task_id'], log_limit) if log_limit else [],
    )
    return snap


def _cpu_usage() -> tuple[int, int]:
    try:
        load = os.getloadavg()[0]
        cores = os.cpu_count() or 1
        return min(100, int((load / cores) * 100)), cores
    except Exception:
        return 0, os.cpu_count() or 1


def _memory_usage() -> tuple[int, float, float]:
    try:
        info = {}
        with open('/proc/meminfo', 'r', encoding='utf-8') as f:
            for line in f:
                key, val = line.split(':', 1)
                info[key] = int(val.strip().split()[0])
        total = info['MemTotal'] / 1024 / 1024
        available = info['MemAvailable'] / 1024 / 1024
        used = total - available
        usage = int((used / total) * 100) if total else 0
        return usage, round(used, 2), round(total, 2)
    except Exception:
        return 0, 0.0, 0.0


def _gpu_usage() -> dict[str, Any]:
    try:
        cmd = [
            'nvidia-smi',
            '--query-gpu=name,utilization.gpu,memory.used,memory.total',
            '--format=csv,noheader,nounits',
        ]
        out = subprocess.check_output(cmd, text=True, timeout=2).strip().splitlines()[0]
        name, util, mem_used, mem_total = [part.strip() for part in out.split(',')]
        return {
            'name': name,
            'usage': int(util),
            'memory_used_mb': int(mem_used),
            'memory_total_mb': int(mem_total),
        }
    except Exception:
        return {
            'name': None,
            'usage': None,
            'memory_used_mb': None,
            'memory_total_mb': None,
        }


def get_resources() -> dict[str, Any]:
    cpu_usage, cores = _cpu_usage()
    mem_usage, mem_used, mem_total = _memory_usage()
    return {
        'cpu': {'usage': cpu_usage, 'cores': cores},
        'memory': {'usage': mem_usage, 'used_gb': mem_used, 'total_gb': mem_total},
        'gpu': _gpu_usage(),
    }


def _dashboard_config(config_path: str | None):
    resolved = str(Path(config_path or DEFAULT_CONFIG_PATH).resolve())
    if resolved not in ALLOWED_CONFIGS:
        raise ValueError("This configuration is not enabled for the dashboard.")
    cfg, resolved = _load_runtime_config(resolved)
    if ACCESS_TOKEN and cfg.get("execution", {}).get("backend") != "docker":
        raise ValueError("Authenticated dashboard runs require the Docker execution backend.")
    return cfg, resolved


def _launch_worker(task: dict, python_bin: str) -> None:
    path = task_store.log_path(task['task_id'])
    path.parent.mkdir(parents=True, exist_ok=True)
    detach = (
        {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt" else {"start_new_session": True}
    )
    with path.open("ab") as log:
        process = subprocess.Popen(
            [python_bin, '-u', '-m', 'frontend.task_worker', str(task_store.root), task['task_id']],
            cwd=str(ARA_ROOT), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env={key: value for key, value in os.environ.items() if key != "ARA_ACCESS_TOKEN"}, **detach,
        )
    threading.Thread(target=process.wait, daemon=True).start()


def _schedule(request: RunRequest, *, resumed_from: str | None = None):
    try:
        cfg, resolved = _dashboard_config(request.config)
        provider, model = configure_api_model(cfg, request.model_provider, request.model_id)
        project_name = validate_pipeline_request(
            cfg, request.topic, request.project_name, start_from=request.start_from, stop_after=request.stop_after,
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    task, created = task_store.reserve(
        project_root=_project_dir(project_name, resolved).resolve(),
        project_name=project_name, config_path=resolved, topic=request.topic.strip(),
        start_from=request.start_from, stop_after=request.stop_after, resumed_from=resumed_from,
        model_provider=provider, model_id=model,
    )
    if created:
        try:
            _launch_worker(task, resolve_execution_python(cfg))
        except OSError as exc:
            task_store.finish(task['task_id'], 'failed', str(exc)[:500])
            raise HTTPException(status_code=503, detail="Unable to start the ARA worker.") from exc
    return {
        'task_id': task['task_id'], 'status': 'started' if created else 'already_running',
        'project_name': project_name,
    }


@app.post('/api/run')
def run_project(request: RunRequest):
    return _schedule(request)


@app.get('/api/models')
def list_api_models():
    try:
        cfg, _ = _dashboard_config(None)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    llm = cfg.get('llm', {})
    return {'providers': provider_catalog(llm), 'default': api_model_selection(llm)}


@app.get('/api/tasks')
def list_tasks():
    return {'tasks': [_snapshot_task(task) for task in task_store.list_recent()]}


@app.get('/api/tasks/{task_id}')
def get_task(task_id: str):
    task_store.reap_stale()
    task = task_store.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail='Task not found')
    return _snapshot_task(task)


@app.post('/api/tasks/{task_id}/resume')
def resume_task(task_id: str):
    task_store.reap_stale()
    task = task_store.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail='Task not found')
    if task['status'] not in {'interrupted', 'failed'}:
        raise HTTPException(status_code=409, detail='Only interrupted or failed tasks can be resumed.')
    try:
        cfg, _ = _dashboard_config(task['config_path'])
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    current_root = (Path(cfg["output"]["projects_dir"]) / task["project_name"]).resolve()
    if current_root != Path(task["project_root"]):
        raise HTTPException(status_code=409, detail='Project directory changed. Start a new run.')
    request = RunRequest(
        topic=task['topic'], project_name=task['project_name'], config=task['config_path'],
        start_from=task['start_from'], stop_after=task['stop_after'],
        model_provider=task.get('model_provider'), model_id=task.get('model_id'),
    )
    return _schedule(request, resumed_from=task_id)


@app.get('/api/projects')
async def list_projects():
    return {'projects': get_all_projects()}


@app.get('/api/projects/{project_id}')
async def get_project(project_id: str):
    record = _paper_record_by_identifier(project_id)
    if record is None:
        raise HTTPException(status_code=404, detail='Project not found')
    return _build_registered_paper_status(record)


@app.get('/api/projects/{project_id}/insights')
async def get_project_insights(project_id: str):
    record = _paper_record_by_identifier(project_id)
    if record is None:
        raise HTTPException(status_code=404, detail='Project not found')
    return _build_project_insights(_pipeline_root_for_record(record))


@app.get('/api/resources')
async def resources():
    return get_resources()


@app.get('/api/status')
async def status():
    projects = get_all_projects()
    active = sum(1 for p in projects if p['current_stage'] not in {'completed', 'unknown'})
    completed = sum(1 for p in projects if p['current_stage'] == 'completed')
    return {
        'timestamp': _now(),
        'projects': {'total': len(projects), 'active': active, 'completed': completed},
        'resources': get_resources(),
    }


def _resolve_project_path(project_id: str, rel_path: str = '') -> Path:
    record = _paper_record_by_identifier(project_id)
    if record is None:
        raise HTTPException(status_code=404, detail='Project not found')
    project_dir = _record_root(record)
    target = (project_dir / rel_path).resolve()
    try:
        target.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail='Invalid path') from exc
    return target


@app.get('/api/files/{project_id}')
async def list_files(project_id: str, path: str = Query(default='')):
    target = _resolve_project_path(project_id, path)
    if not target.exists() or not target.is_dir():
        raise HTTPException(status_code=404, detail='Directory not found')
    record = _paper_record_by_identifier(project_id)
    if record is None:
        raise HTTPException(status_code=404, detail='Project not found')
    project_dir = _record_root(record).resolve()
    files = []
    for item in sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
        stat = item.stat()
        files.append({
            'name': item.name,
            'type': 'file' if item.is_file() else 'directory',
            'path': str(item.relative_to(project_dir)),
            'size': stat.st_size if item.is_file() else None,
            'modified': datetime.fromtimestamp(stat.st_mtime).isoformat(timespec='seconds'),
        })
    rel = '/' if target == project_dir else str(target.relative_to(project_dir))
    return {'path': rel, 'files': files}


@app.get('/api/files/{project_id}/content')
async def file_content(project_id: str, path: str):
    target = _resolve_project_path(project_id, path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail='File not found')
    if target.stat().st_size > 1024 * 1024:
        raise HTTPException(status_code=413, detail='File too large to preview')
    try:
        return {
            'content': target.read_text(encoding='utf-8'),
            'content_type': 'text/plain',
            'size': target.stat().st_size,
        }
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=415, detail='Binary file cannot be previewed') from exc


@app.get('/api/files/{project_id}/download')
async def file_download(project_id: str, path: str):
    target = _resolve_project_path(project_id, path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail='File not found')
    return FileResponse(str(target), filename=target.name)


@app.get('/api/files/{project_id}/pdf')
async def file_pdf(project_id: str, path: str):
    target = _resolve_project_path(project_id, path)
    if not target.exists() or not target.is_file() or target.suffix.lower() != '.pdf':
        raise HTTPException(status_code=404, detail='PDF not found')
    return FileResponse(str(target), media_type='application/pdf', filename=target.name)


@app.websocket('/ws')
async def ws_updates(websocket: WebSocket):
    if not await _accept_dashboard_socket(websocket):
        return
    try:
        while True:
            try:
                message = await asyncio.wait_for(websocket.receive(), timeout=0.001)
                if message.get('type') == 'websocket.disconnect':
                    return
            except TimeoutError:
                pass
            recent = await asyncio.to_thread(task_store.list_recent)
            tasks = {task['task_id']: _snapshot_task(task, log_limit=50) for task in recent}
            await websocket.send_json({
                'type': 'update',
                'timestamp': _now(),
                'projects': get_all_projects(),
                'resources': get_resources(),
                'tasks': tasks,
            })
            await asyncio.sleep(1.0)
    except (WebSocketDisconnect, RuntimeError, OSError, asyncio.CancelledError):
        return


@app.websocket('/ws/tasks/{task_id}')
async def ws_task(websocket: WebSocket, task_id: str):
    if not await _accept_dashboard_socket(websocket):
        return
    try:
        while True:
            try:
                message = await asyncio.wait_for(websocket.receive(), timeout=0.001)
                if message.get('type') == 'websocket.disconnect':
                    return
            except TimeoutError:
                pass
            await asyncio.to_thread(task_store.reap_stale)
            task = await asyncio.to_thread(task_store.get, task_id)
            if task is None:
                await websocket.close(code=1008)
                return
            await websocket.send_json(_snapshot_task(task))
            await asyncio.sleep(1.0)
    except (WebSocketDisconnect, RuntimeError, OSError, asyncio.CancelledError):
        return


@app.get('/')
async def serve_index():
    index = DIST_DIR / 'index.html'
    if index.exists():
        return FileResponse(str(index))
    return {'message': 'Frontend not built yet. Run npm install && npm run build inside frontend/'}


@app.get('/{path:path}')
async def serve_static(path: str):
    target = (DIST_DIR / path).resolve()
    try:
        target.relative_to(DIST_DIR.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail='Not found') from exc
    if target.exists() and target.is_file():
        return FileResponse(str(target))
    index = DIST_DIR / 'index.html'
    if index.exists():
        return FileResponse(str(index))
    raise HTTPException(status_code=404, detail='Not found')


if __name__ == '__main__':
    import uvicorn

    uvicorn.run(app, host=API_HOST, port=int(os.getenv("ARA_API_PORT", "8000")))
