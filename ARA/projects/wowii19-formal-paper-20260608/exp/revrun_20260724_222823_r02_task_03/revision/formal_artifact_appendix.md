# Formal artifact audit appendix

This appendix embeds every byte of each available raw audit stream. An empty fenced block represents a genuinely zero-byte file; it is not a truncation marker.

## Command provenance and exit status

| Field | Recorded value |
|---|---|
| Audit command argv | not recorded (audit_process is absent or has no argv) |
| Working directory | unavailable |
| Shell | unavailable |
| Audit launched | no |
| Child Lean exit status | unavailable |
| Raw exit-status parse | empty |
| Wrapper exit status | 1 |
| Toolchain version | unavailable |
| Manifest SHA-256 | 041a86826237a556c9b1cca1ac79f0875e1a00d6ce8d705a1b5f10bd34e1570c |
| Strong machine-checked claim gate | not passed |

The child exit status is reported as unavailable when the raw exit-status file is empty or invalid; the wrapper status is not substituted for a missing child status.

## Per-declaration audit evidence

| Declaration | Child status | Parsed | Axioms | sorryAx | Outcome | Claim label |
|---|---:|---:|---:|---:|---|---|
| `wowii19_formal_conjectures_original_shape` | unavailable | no | unavailable | unavailable | unresolved | unresolved |
| `SimpleGraph.conjecture13` | unavailable | no | unavailable | unavailable | unresolved | unresolved |

## Raw artifact integrity

| Artifact | Source path | Bytes | SHA-256 | Manifest-hash check |
|---|---|---:|---|---|
| stdout | ../revrun_20260724_222823_r02_task_01/formal_audit/AxiomAudit.stdout.txt | 0 | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | not_declared |
| stderr | ../revrun_20260724_222823_r02_task_01/formal_audit/AxiomAudit.stderr.txt | 0 | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | not_declared |
| exitcode | ../revrun_20260724_222823_r02_task_01/formal_audit/AxiomAudit.exitcode | 0 | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | not_declared |

## Recorded trust-boundary input hashes

No trust-boundary input hashes were recorded in the audit manifest.

## Complete AxiomAudit stdout

Source: `../revrun_20260724_222823_r02_task_01/formal_audit/AxiomAudit.stdout.txt`  
Bytes: 0  
SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The stream contains zero bytes; the fenced block is intentionally empty.

```text
```

## Complete AxiomAudit stderr

Source: `../revrun_20260724_222823_r02_task_01/formal_audit/AxiomAudit.stderr.txt`  
Bytes: 0  
SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The stream contains zero bytes; the fenced block is intentionally empty.

```text
```

## Complete AxiomAudit exit-status file

Source: `../revrun_20260724_222823_r02_task_01/formal_audit/AxiomAudit.exitcode`  
Bytes: 0  
SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

The stream contains zero bytes; the fenced block is intentionally empty.

```text
```

## Wrapper diagnostics

The following is the complete `errors` value from the formal audit manifest.

```json
[
  {
    "phase": "project_discovery",
    "type": "AuditError",
    "message": "no enclosing lakefile.lean or lakefile.toml for /home/biostar/work/projects/ara/projects/wowii19-formal-paper-20260608/writing/paper/supplement/lean_artifact/AxiomAudit.lean"
  }
]
```
