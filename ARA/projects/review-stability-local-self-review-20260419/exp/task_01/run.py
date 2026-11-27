from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def infer_project_and_batch(path: Path) -> tuple[str, str, str]:
    rel_parts = path.relative_to(repo_root()).parts
    batch = rel_parts[1]
    if path.parent.name.startswith("run_"):
        project = path.parent.parent.name
        sample = path.parent.name
    else:
        project = path.parent.name
        sample = path.parent.name
    return project, batch, sample


def main() -> None:
    root = repo_root()
    out_dir = Path(__file__).resolve().parent
    rows = []

    for path in sorted(root.glob("review_batches/**/review.json")):
        project, batch, sample = infer_project_and_batch(path)
        payload = load_json(path)
        scores = payload.get("scores", {}) if isinstance(payload.get("scores"), dict) else {}
        external_review = payload.get("external_review")
        rows.append(
            {
                "project": project,
                "batch": batch,
                "sample": sample,
                "review_path": str(path.relative_to(root)),
                "has_external_review": int(bool(external_review)),
                "overall": float(scores.get("overall", 0) or 0),
                "clarity": float(scores.get("clarity", 0) or 0),
                "soundness": float(scores.get("soundness", 0) or 0),
                "significance": float(scores.get("significance", 0) or 0),
                "novelty": float(scores.get("novelty", 0) or 0),
                "strength_count": len(payload.get("strengths") or []),
                "weakness_count": len(payload.get("weaknesses") or []),
                "required_change_count": len(payload.get("required_changes") or []),
                "scientific_gap_count": len(
                    [
                        item
                        for item in (payload.get("change_requests") or [])
                        if isinstance(item, dict) and not bool(item.get("text_only", False))
                    ]
                ),
            }
        )

    corpus = pd.DataFrame(rows)
    if corpus.empty:
        raise RuntimeError("No reviews found")

    local_corpus = corpus[corpus["has_external_review"] == 0].copy()
    local_corpus["decision_ge6"] = (local_corpus["overall"] >= 6.0).astype(int)

    group_rows = []
    by_batch_project = local_corpus.groupby(["project", "batch"])
    for (project, batch), frame in by_batch_project:
        group_rows.append(
            {
                "project": project,
                "batch": batch,
                "n_reviews": int(len(frame)),
                "same_batch_repeated": int(len(frame) > 1),
                "mean_overall": float(frame["overall"].mean()),
                "std_overall": float(frame["overall"].std(ddof=0) if len(frame) > 1 else 0.0),
            }
        )
    group_manifest = pd.DataFrame(group_rows).sort_values(["same_batch_repeated", "n_reviews"], ascending=[False, False])

    corpus.to_csv(out_dir / "review_corpus_all.csv", index=False)
    local_corpus.to_csv(out_dir / "review_corpus.csv", index=False)
    group_manifest.to_csv(out_dir / "project_version_manifest.csv", index=False)

    results = {
        "all_reviews": int(len(corpus)),
        "local_reviews": int(len(local_corpus)),
        "projects": int(local_corpus["project"].nunique()),
        "same_batch_repeated_groups": int((group_manifest["same_batch_repeated"] == 1).sum()),
        "multi_review_projects": int((local_corpus.groupby("project").size() > 1).sum()),
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
