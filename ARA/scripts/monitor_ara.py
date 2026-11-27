#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO_ROOT))

from ara.config import load_config
from ara.orchestrator import PIPELINE_STAGES

RELEVANT_PATTERNS = [
    'pipeline_results.json',
    'idea/proposal.md',
    'idea/metadata.json',
    'exp/task_plan.json',
    'exp/results_summary.json',
    'exp/task_*/status.json',
    'exp/task_*/results.json',
    'exp/task_*/stderr.txt',
    'exp/task_*/stdout.txt',
    'analysis_reports/status.json',
    'analysis_reports/index.json',
    'analysis_reports/report_*/analysis_report.md',
    'analysis_reports/report_*/metadata.json',
    'drafts/status.json',
    'drafts/manuscript_scaffold.md',
    'drafts/claim_evidence_matrix.md',
    'drafts/figure_options.md',
    'drafts/author_decisions.md',
    'drafts/draft_metadata.json',
    'writing/paper/main.tex',
    'writing/paper/main.pdf',
    'writing/revisions/status.json',
    'writing/revisions/history.json',
    'writing/submission/status.json',
    'writing/submission/manifest.json',
]

IGNORE_SNIPPETS = (
    '/cache/',
    '/assets/',
    '/artifacts/',
    '/model_checkpoint/',
    '/condition_results/',
    '/data/',
    '/outputs/',
)

@dataclass
class ProcInfo:
    pid: int
    ppid: int
    etimes: int
    args: str

@dataclass
class ActiveRun:
    pid: int
    etimes: int
    topic: str
    project_name: str
    config_path: str
    start_from: str
    stop_after: str | None
    project_dir: str
    codex_child_max_age: int
    run_child_max_age: int

@dataclass
class Anomaly:
    project_name: str
    project_dir: str
    kind: str
    stage: str | None
    summary: str
    evidence: list[str]
    pid: int | None = None


def slugify_topic(topic: str) -> str:
    slug = topic.lower()[:60]
    for ch in " ,:;'\"!?/\\()[]{}":
        slug = slug.replace(ch, '-')
    return '-'.join(part for part in slug.split('-') if part)


def run_cmd(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True)


def list_processes() -> list[ProcInfo]:
    out = run_cmd(['ps', '-eo', 'pid=,ppid=,etimes=,args='])
    procs: list[ProcInfo] = []
    for line in out.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) < 4:
            continue
        pid, ppid, etimes, args = parts
        procs.append(ProcInfo(pid=int(pid), ppid=int(ppid), etimes=int(etimes), args=args))
    return procs


def descendant_map(procs: list[ProcInfo]) -> dict[int, list[ProcInfo]]:
    children: dict[int, list[ProcInfo]] = {}
    for p in procs:
        children.setdefault(p.ppid, []).append(p)
    return children


def collect_descendants(root_pid: int, children: dict[int, list[ProcInfo]]) -> list[ProcInfo]:
    result: list[ProcInfo] = []
    stack = [root_pid]
    seen: set[int] = set()
    while stack:
        pid = stack.pop()
        for child in children.get(pid, []):
            if child.pid in seen:
                continue
            seen.add(child.pid)
            result.append(child)
            stack.append(child.pid)
    return result


def parse_run_args(args_line: str) -> dict[str, Any] | None:
    if 'python3 run.py' not in args_line and 'python run.py' not in args_line:
        return None
    try:
        toks = shlex.split(args_line)
    except ValueError:
        toks = args_line.split()
    if 'run.py' not in toks:
        return None
    idx = toks.index('run.py')
    rest = toks[idx + 1 :]
    topic_parts: list[str] = []
    name = None
    config = 'config.yaml'
    start_from = 'ideation'
    stop_after = None
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok in ('--name', '-n') and i + 1 < len(rest):
            name = rest[i + 1]
            i += 2
        elif tok in ('--config', '-c') and i + 1 < len(rest):
            config = rest[i + 1]
            i += 2
        elif tok == '--start-from' and i + 1 < len(rest):
            start_from = rest[i + 1]
            i += 2
        elif tok == '--stop-after' and i + 1 < len(rest):
            stop_after = rest[i + 1]
            i += 2
        elif tok.startswith('-'):
            i += 1
        else:
            topic_parts.append(tok)
            i += 1
    topic = ' '.join(topic_parts).strip()
    if not topic:
        return None
    if not name:
        name = slugify_topic(topic)
    return {
        'topic': topic,
        'project_name': name,
        'config_path': config,
        'start_from': start_from,
        'stop_after': stop_after,
    }


def load_state(state_path: Path) -> dict[str, Any]:
    if state_path.exists():
        try:
            return json.loads(state_path.read_text(encoding='utf-8'))
        except Exception:
            pass
    return {'dispatches': {}}


def save_state(state_path: Path, state: dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding='utf-8')


def project_last_activity(project_dir: Path) -> tuple[float | None, str | None]:
    newest_ts: float | None = None
    newest_path: str | None = None
    for pattern in RELEVANT_PATTERNS:
        for fp in project_dir.glob(pattern):
            if not fp.is_file():
                continue
            s = str(fp)
            if any(part in s for part in IGNORE_SNIPPETS):
                continue
            try:
                ts = fp.stat().st_mtime
            except FileNotFoundError:
                continue
            if newest_ts is None or ts > newest_ts:
                newest_ts = ts
                newest_path = s
    return newest_ts, newest_path


def infer_stage_from_pipeline(project_dir: Path) -> tuple[str | None, dict[str, Any] | None]:
    pipeline = project_dir / 'pipeline_results.json'
    if not pipeline.exists():
        return None, None
    try:
        data = json.loads(pipeline.read_text(encoding='utf-8'))
    except Exception:
        return None, None
    for stage in reversed(PIPELINE_STAGES):
        if stage in data:
            return stage, data
    return None, data


def latest_task_failure(project_dir: Path) -> tuple[str | None, list[str]]:
    evidence: list[str] = []
    latest_label = None
    latest_mtime = 0.0
    for status_path in project_dir.glob('exp/task_*/status.json'):
        try:
            data = json.loads(status_path.read_text(encoding='utf-8'))
        except Exception:
            continue
        if data.get('status') != 'failed':
            continue
        mtime = status_path.stat().st_mtime
        if mtime > latest_mtime:
            latest_mtime = mtime
            latest_label = status_path.parent.name
            evidence = [f'{status_path}: failed']
            stderr = status_path.parent / 'stderr.txt'
            if stderr.exists():
                tail = stderr.read_text(encoding='utf-8', errors='ignore')[-1200:]
                evidence.append(f'{stderr}: {tail.strip()}')
            results = status_path.parent / 'results.json'
            if results.exists():
                try:
                    results_data = json.loads(results.read_text(encoding='utf-8'))
                    evidence.append(f'{results}: {json.dumps(results_data)[:800]}')
                except Exception:
                    pass
    return latest_label, evidence


def detect_active_runs(repo_root: Path, cfg_path: Path) -> list[ActiveRun]:
    cfg = load_config(str(cfg_path))
    projects_dir = Path(cfg['output']['projects_dir'])
    procs = list_processes()
    children = descendant_map(procs)
    runs: list[ActiveRun] = []
    for proc in procs:
        parsed = parse_run_args(proc.args)
        if not parsed:
            continue
        project_dir = projects_dir / parsed['project_name']
        descendants = collect_descendants(proc.pid, children)
        codex_ages = [p.etimes for p in descendants if 'codex exec' in p.args]
        run_ages = [p.etimes for p in descendants if p.args.endswith('/run.py') or '/run.py' in p.args]
        runs.append(
            ActiveRun(
                pid=proc.pid,
                etimes=proc.etimes,
                topic=parsed['topic'],
                project_name=parsed['project_name'],
                config_path=parsed['config_path'],
                start_from=parsed['start_from'],
                stop_after=parsed['stop_after'],
                project_dir=str(project_dir),
                codex_child_max_age=max(codex_ages) if codex_ages else 0,
                run_child_max_age=max(run_ages) if run_ages else 0,
            )
        )
    return runs


def anomaly_key(anomaly: Anomaly) -> str:
    payload = json.dumps({
        'project_name': anomaly.project_name,
        'kind': anomaly.kind,
        'stage': anomaly.stage,
        'summary': anomaly.summary,
        'evidence': anomaly.evidence,
    }, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()[:16]


def build_codex_prompt(anomaly: Anomaly, repo_root: Path) -> str:
    evidence = '\n'.join(f'- {item}' for item in anomaly.evidence[:12])
    return f'''You are operating inside the ARA repository at {repo_root}.

An active monitoring rule detected an ARA pipeline anomaly.

Project: {anomaly.project_name}
Project path: {anomaly.project_dir}
Anomaly type: {anomaly.kind}
Stage: {anomaly.stage or "unknown"}
Summary: {anomaly.summary}
Evidence:
{evidence}

Required actions:
1. Inspect the project files, pipeline_results.json, exp/task_*/status.json, stderr.txt, analysis_reports, and draft artifacts as needed.
2. Diagnose the immediate blocker.
3. Apply the minimal safe fix in the repository.
4. Resume the pipeline from the correct stage for project "{anomaly.project_name}" using config.yaml.
5. Stop after the pipeline progresses past the blocked stage, or if there is a hard blocker you cannot resolve locally.
6. Summarize the fix and any remaining blocker in your final response.

Constraints:
- Do not commit or push.
- Do not add heavy caches, checkpoints, or raw artifacts to git.
- Prefer bounded fixes over broad refactors.
'''


def dispatch_codex(anomaly: Anomaly, repo_root: Path, state: dict[str, Any], state_path: Path, *, model: str, reasoning_effort: str, cooldown_seconds: int, dry_run: bool, run_pid: int | None = None) -> None:
    key = anomaly_key(anomaly)
    dispatches = state.setdefault('dispatches', {})
    record = dispatches.get(anomaly.project_name)
    now = int(time.time())
    if record:
        pid = int(record.get('pid', 0) or 0)
        last_key = record.get('key')
        last_ts = int(record.get('ts', 0) or 0)
        if pid and Path(f'/proc/{pid}').exists():
            return
        if last_key == key and int(record.get('run_pid', 0) or 0) == int(run_pid or 0) and now - last_ts < cooldown_seconds:
            return
    prompt = build_codex_prompt(anomaly, repo_root)
    log_dir = repo_root / '.monitor' / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    log_path = log_dir / f'{anomaly.project_name}-{stamp}.log'
    cmd = [
        shutil.which('codex') or 'codex',
        'exec',
        '--skip-git-repo-check',
        '-s', 'workspace-write',
        '-m', model,
        '-c', f'model_reasoning_effort={reasoning_effort}',
        '-c', 'model_verbosity=low',
        prompt,
    ]
    print(f'[dispatch] {anomaly.project_name}: {anomaly.summary}')
    if dry_run:
        print('[dispatch] dry-run only')
        print(' '.join(shlex.quote(c) for c in cmd[:8]), '...')
        return
    with log_path.open('w', encoding='utf-8') as log_file:
        proc = subprocess.Popen(cmd, cwd=repo_root, stdout=log_file, stderr=subprocess.STDOUT)
    dispatches[anomaly.project_name] = {
        'pid': proc.pid,
        'ts': now,
        'key': key,
        'log_path': str(log_path),
        'kind': anomaly.kind,
        'summary': anomaly.summary,
        'run_pid': int(run_pid or 0),
    }
    save_state(state_path, state)


def detect_anomalies(runs: list[ActiveRun], repo_root: Path, cfg_path: Path, *, stall_seconds: int, codex_stall_seconds: int, run_min_age: int, error_lookback_seconds: int) -> list[Anomaly]:
    cfg = load_config(str(cfg_path))
    projects_dir = Path(cfg['output']['projects_dir'])
    anomalies: list[Anomaly] = []
    active_projects = {r.project_name for r in runs}

    for run in runs:
        project_dir = Path(run.project_dir)
        latest_ts, latest_path = project_last_activity(project_dir)
        stage, pipeline = infer_stage_from_pipeline(project_dir)
        if run.codex_child_max_age >= codex_stall_seconds:
            anomalies.append(Anomaly(
                project_name=run.project_name,
                project_dir=str(project_dir),
                kind='codex_timeout_or_hang',
                stage=stage,
                summary=f'codex exec child alive for {run.codex_child_max_age}s',
                evidence=[
                    f'run_pid={run.pid}',
                    f'project={project_dir}',
                    f'codex_child_max_age={run.codex_child_max_age}',
                    f'latest_artifact={latest_path or "none"}',
                ],
                pid=run.pid,
            ))
            continue
        if run.etimes >= run_min_age and latest_ts is not None and time.time() - latest_ts >= stall_seconds:
            anomalies.append(Anomaly(
                project_name=run.project_name,
                project_dir=str(project_dir),
                kind='stalled_no_progress',
                stage=stage,
                summary=f'no project artifact update for {int(time.time() - latest_ts)}s',
                evidence=[
                    f'run_pid={run.pid}',
                    f'run_elapsed={run.etimes}',
                    f'latest_artifact={latest_path}',
                    f'latest_artifact_age={int(time.time() - latest_ts)}',
                ],
                pid=run.pid,
            ))
            continue
        task_label, task_evidence = latest_task_failure(project_dir)
        if task_label and run.etimes >= run_min_age:
            status_path = project_dir / 'exp' / task_label / 'status.json'
            try:
                age = int(time.time() - status_path.stat().st_mtime)
            except FileNotFoundError:
                age = error_lookback_seconds + 1
            if age <= error_lookback_seconds:
                anomalies.append(Anomaly(
                    project_name=run.project_name,
                    project_dir=str(project_dir),
                    kind='task_failure',
                    stage='experiment',
                    summary=f'{task_label} failed recently while run is still active',
                    evidence=task_evidence,
                    pid=run.pid,
                ))

    for project_dir in projects_dir.iterdir():
        if not project_dir.is_dir() or project_dir.name in active_projects:
            continue
        stage, pipeline = infer_stage_from_pipeline(project_dir)
        if not pipeline or not stage:
            continue
        stage_result = pipeline.get(stage) or {}
        if stage_result.get('status') != 'error':
            continue
        pipeline_path = project_dir / 'pipeline_results.json'
        age = int(time.time() - pipeline_path.stat().st_mtime)
        if age > error_lookback_seconds:
            continue
        task_label, task_evidence = latest_task_failure(project_dir)
        evidence = [f'pipeline={pipeline_path}', f'latest_stage={stage}']
        if task_label:
            evidence.extend(task_evidence)
        anomalies.append(Anomaly(
            project_name=project_dir.name,
            project_dir=str(project_dir),
            kind='pipeline_error',
            stage=stage,
            summary=f'pipeline_results.json reports {stage}=error',
            evidence=evidence,
        ))

    return anomalies


def print_report(runs: list[ActiveRun], anomalies: list[Anomaly]) -> None:
    print(f'active_runs={len(runs)} anomalies={len(anomalies)}')
    for run in runs:
        print(f'[run] {run.project_name} pid={run.pid} elapsed={run.etimes}s codex_max={run.codex_child_max_age}s run_child_max={run.run_child_max_age}s start={run.start_from} stop={run.stop_after}')
    for anomaly in anomalies:
        print(f'[anomaly] {anomaly.project_name} kind={anomaly.kind} stage={anomaly.stage} summary={anomaly.summary}')
        for item in anomaly.evidence[:4]:
            print(f'  - {item}')


def main() -> int:
    parser = argparse.ArgumentParser(description='Watch ARA runs and dispatch Codex remediation on hangs/timeouts.')
    parser.add_argument('--config', default=str(REPO_ROOT / 'config.yaml'))
    parser.add_argument('--repo-root', default=str(REPO_ROOT))
    parser.add_argument('--interval', type=int, default=60)
    parser.add_argument('--stall-seconds', type=int, default=900)
    parser.add_argument('--codex-stall-seconds', type=int, default=900)
    parser.add_argument('--run-min-age', type=int, default=600)
    parser.add_argument('--error-lookback-seconds', type=int, default=1800)
    parser.add_argument('--cooldown-seconds', type=int, default=1800)
    parser.add_argument('--model', default='gpt-5.4')
    parser.add_argument('--reasoning-effort', default='high')
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    cfg_path = Path(args.config).resolve()
    state_path = repo_root / '.monitor' / 'watchdog_state.json'

    while True:
        state = load_state(state_path)
        runs = detect_active_runs(repo_root, cfg_path)
        anomalies = detect_anomalies(
            runs,
            repo_root,
            cfg_path,
            stall_seconds=args.stall_seconds,
            codex_stall_seconds=args.codex_stall_seconds,
            run_min_age=args.run_min_age,
            error_lookback_seconds=args.error_lookback_seconds,
        )
        print_report(runs, anomalies)
        for anomaly in anomalies:
            dispatch_codex(
                anomaly,
                repo_root,
                state,
                state_path,
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                cooldown_seconds=args.cooldown_seconds,
                dry_run=args.dry_run,
                run_pid=anomaly.pid,
            )
        if args.once:
            return 0
        time.sleep(args.interval)


if __name__ == '__main__':
    raise SystemExit(main())
