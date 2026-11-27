#!/usr/bin/env python3
"""Build the review-facing manifest and compact exact-artifact packet."""

from __future__ import annotations

import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
ARTIFACTS = PROJECT_ROOT / "result_bundle" / "artifacts"
PAPER = PROJECT_ROOT / "writing" / "paper"
SUPPLEMENT = PAPER / "supplement"


def main() -> None:
    certificate = json.loads(
        (ARTIFACTS / "verification_certificate.json").read_text(
            encoding="utf-8"
        )
    )
    hashes = (ARTIFACTS / "SHA256SUMS").read_text(encoding="utf-8").strip()
    hash_by_name = {
        name: digest
        for digest, name in (
            line.split(maxsplit=1) for line in hashes.splitlines()
        )
    }
    verifier = (ARTIFACTS / "verify_wowii_391.py").read_text(
        encoding="utf-8"
    )
    commands = (PAPER / "math_commands.tex").read_text(encoding="utf-8")

    files = sorted(path for path in SUPPLEMENT.iterdir() if path.is_file())
    rows = "\n".join(
        f"| `{path.name}` | {path.stat().st_size} |"
        for path in files
    )
    manifest = f"""# Review supplement manifest

The following files are physically included in `supplement/`.  The Python
checker and JSON certificate are the executable basis for the
computer-assisted minimum-order claim; the natural-language proof remains
independent of them.

The submission-ready file `wowii391_computational_support.v1.zip` contains
this complete directory together with this manifest.  Its SHA-256 digest and
byte size are recorded externally in `SUPPLEMENT_ARCHIVE_MANIFEST.json`, so
the archive does not contain a self-referential digest.

| File | Bytes |
|---|---:|
{rows}

From `supplement/`, verify integrity with:

```bash
sha256sum -c SHA256SUMS
```

From an unpacked copy of `supplement/`, reproduce and compare the certificate
without overwriting the archived copy:

```bash
python verify_wowii_391.py \\
  --output verification_certificate.regenerated.json \\
  --compare-to verification_certificate.json --quiet
```

The graph6 record `DBc` is the encoding of the chosen Read--Wilson Atlas
representative and does not encode the numerical labeling displayed in the
paper.

Reviewed artifact identifiers:

- `verify_wowii_391.py`: `{hash_by_name["verify_wowii_391.py"]}`
- `verification_certificate.json`:
  `{hash_by_name["verification_certificate.json"]}`
"""
    (PAPER / "supplement_manifest.md").write_text(
        manifest,
        encoding="utf-8",
    )

    radius_two = certificate["diameter_four_tree_formula_audit"]
    summary = {
        "schema_version": certificate["schema_version"],
        "environment": certificate["environment"],
        "five_vertex_witness": certificate["five_vertex_witness"],
        "subdivided_star_formula_checks": len(
            certificate["finite_family_formula_audit"]
        ),
        "unbounded_gap_caterpillar_formula_checks": [
            {
                "m": record["m"],
                "gap": record["observed"]["violation_gap"],
                "pass": record["all_formula_checks_pass"],
            }
            for record in certificate[
                "unbounded_gap_caterpillar_formula_audit"
            ]
        ],
        "diameter_at_most_three_formula_checks": {
            "stars": len(
                certificate[
                    "diameter_at_most_three_tree_formula_audit"
                ]["star_records"]
            ),
            "double_stars": len(
                certificate[
                    "diameter_at_most_three_tree_formula_audit"
                ]["double_star_records"]
            ),
            "all_pass": certificate[
                "diameter_at_most_three_tree_formula_audit"
            ]["all_formula_checks_pass"],
        },
        "diameter_four_formula_checks": {
            "record_count": radius_two["record_count"],
            "max_order": radius_two["max_order"],
            "all_pass": radius_two["all_formula_checks_pass"],
        },
        "graph_atlas_audit": certificate["graph_atlas_audit"],
    }
    packet = f"""# Exact artifact review packet

This packet makes the computer-assisted claim directly auditable inside the
ARA review prompt.  The full files are also present under `supplement/`.
Universal radius-two statements are proved in the paper and proof note; the
checker supplies regression tests and the finite Graph Atlas certificate.

## Complete executable verifier

The verifier appears first so that it remains complete even in review systems
that cap the length of individual attachments.

```python
{verifier}
```

## Exact certificate digest

```json
{json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True)}
```

## Theorem-environment and macro definitions

```tex
{commands}
```

## SHA-256 inventory

```text
{hashes}
```
"""
    (PAPER / "formal_artifact_review_packet.md").write_text(
        packet,
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
