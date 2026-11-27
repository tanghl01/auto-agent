from __future__ import annotations

import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import json
import math
import random
import re
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split


SEED = 42
OPENREVIEW_API = "https://api.openreview.net/notes"
DEFAULT_CONFIG = {
    "seed": SEED,
    "max_examples": 12000,
    "min_train_examples": 3000,
    "min_eval_examples": 500,
    "min_scored_heldout_examples": 300,
    "near_threshold_fraction": 0.25,
    "near_threshold_max_examples": 1000,
    "openreview_venues": [
        {"venue": "ICLR", "years": [2024, 2023, 2022, 2021, 2020, 2019, 2018]},
        {"venue": "NeurIPS", "years": [2024, 2023, 2022, 2021, 2020, 2019]},
    ],
    "request_timeout_sec": 60,
    "page_size": 1000,
    "threshold_definition": {
        "type": "training_accuracy_maximizing_midpoint",
        "signed_margin_formula": "normalized_overall_score - threshold",
    },
}

ACCEPT_PATTERNS = [
    r"\baccept\b",
    r"\bposter\b",
    r"\boral\b",
    r"\bspotlight\b",
    r"\btop[\s-]?5%\b",
    r"\btop[\s-]?25%\b",
    r"\bworkshop\b",
    r"\bpublished\b",
]
REJECT_PATTERNS = [
    r"\breject\b",
    r"\bdesk reject\b",
    r"\bwithdrawn\b",
    r"\bdecline\b",
    r"\bnot accepted\b",
]
TEXT_KEYS = [
    "title",
    "abstract",
    "summary",
    "tl_dr",
    "keywords",
]
DECISION_KEYS = [
    "decision",
    "recommendation",
    "final_decision",
    "venue",
]
SCORE_KEY_HINTS = [
    "rating",
    "recommendation",
    "overall",
    "score",
    "assessment",
    "confidence",
]


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def ensure_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): ensure_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [ensure_jsonable(v) for v in value]
    if isinstance(value, tuple):
        return [ensure_jsonable(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if math.isnan(float(value)):
            return None
        return float(value)
    if isinstance(value, Path):
        return str(value)
    return value


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(ensure_jsonable(obj), indent=2, sort_keys=True), encoding="utf-8")


def load_config(project_dir: Path) -> Dict[str, Any]:
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    config_path = project_dir / "config.json"
    if config_path.exists():
        user_config = json.loads(config_path.read_text(encoding="utf-8"))
        for key, value in user_config.items():
            config[key] = value
    return config


def http_get_json(url: str, params: Dict[str, Any], timeout: int) -> Dict[str, Any]:
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    full_url = f"{url}?{query}"
    request = urllib.request.Request(
        full_url,
        headers={
            "User-Agent": "peer-review-dataset-builder/1.0",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return json.loads(response.read().decode(charset))


def flatten_content_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float, np.integer, np.floating)):
        return str(value)
    if isinstance(value, list):
        parts = [flatten_content_value(v) for v in value]
        return " | ".join([p for p in parts if p])
    if isinstance(value, dict):
        for key in ["value", "text", "title", "name"]:
            if key in value:
                flattened = flatten_content_value(value.get(key))
                if flattened:
                    return flattened
        parts = [flatten_content_value(v) for v in value.values()]
        return " | ".join([p for p in parts if p])
    return str(value).strip()


def normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")


def extract_number_and_scale(text: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    if not text:
        return None, None, None
    cleaned = text.replace(",", " ").strip()
    range_match = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:/|out of)\s*(-?\d+(?:\.\d+)?)", cleaned, flags=re.I)
    if range_match:
        value = float(range_match.group(1))
        maximum = float(range_match.group(2))
        minimum = 0.0
        return value, minimum, maximum
    nums = re.findall(r"-?\d+(?:\.\d+)?", cleaned)
    if not nums:
        return None, None, None
    value = float(nums[0])
    if len(nums) >= 2:
        remaining = [float(x) for x in nums[1:]]
        positive_remaining = [x for x in remaining if x > value]
        if positive_remaining:
            maximum = max(positive_remaining)
            minimum = 0.0
            return value, minimum, maximum
    return value, None, None


def classify_decision(text: str) -> Optional[int]:
    if not text:
        return None
    lowered = text.lower()
    if any(re.search(pattern, lowered) for pattern in REJECT_PATTERNS):
        return 0
    if any(re.search(pattern, lowered) for pattern in ACCEPT_PATTERNS):
        return 1
    return None


def is_review_invitation(invitation: str) -> bool:
    lowered = invitation.lower()
    if "decision" in lowered:
        return False
    return any(token in lowered for token in ["official_review", "review", "meta_review"])


def looks_like_score_key(key: str) -> bool:
    lowered = normalize_key(key)
    return any(hint in lowered for hint in SCORE_KEY_HINTS)


def fetch_openreview_submissions(venue: str, year: int, timeout: int, page_size: int) -> List[Dict[str, Any]]:
    invitation = f"{venue}.cc/{year}/Conference/-/Blind_Submission"
    offset = 0
    submissions: List[Dict[str, Any]] = []
    safe_print(f"[fetch] venue={venue} year={year} invitation={invitation}")
    while True:
        payload = http_get_json(
            OPENREVIEW_API,
            {
                "invitation": invitation,
                "details": "replies",
                "limit": page_size,
                "offset": offset,
            },
            timeout=timeout,
        )
        notes = payload.get("notes", [])
        if not notes:
            break
        submissions.extend(notes)
        safe_print(f"[fetch]   got {len(notes)} notes at offset={offset}")
        if len(notes) < page_size:
            break
        offset += page_size
    return submissions


def fetch_forum_replies(forum_id: str, timeout: int, page_size: int) -> List[Dict[str, Any]]:
    offset = 0
    replies: List[Dict[str, Any]] = []
    while True:
        payload = http_get_json(
            OPENREVIEW_API,
            {
                "forum": forum_id,
                "limit": page_size,
                "offset": offset,
            },
            timeout=timeout,
        )
        notes = payload.get("notes", [])
        if not notes:
            break
        replies.extend(notes)
        if len(notes) < page_size:
            break
        offset += page_size
    return replies


def extract_content_map(note: Dict[str, Any]) -> Dict[str, str]:
    content = note.get("content") or {}
    out: Dict[str, str] = {}
    for key, value in content.items():
        flattened = flatten_content_value(value)
        if flattened:
            out[normalize_key(key)] = flattened
    return out


def gather_decision(submission: Dict[str, Any], replies: List[Dict[str, Any]]) -> Tuple[Optional[str], Optional[str], Optional[int]]:
    candidates: List[Tuple[str, str]] = []
    all_notes = [submission] + replies
    for note in all_notes:
        content_map = extract_content_map(note)
        invitation = flatten_content_value(note.get("invitation"))
        for key, value in content_map.items():
            if key in [normalize_key(k) for k in DECISION_KEYS] or "decision" in key or "venue" == key:
                candidates.append((key, value))
        if "decision" in invitation.lower():
            for key, value in content_map.items():
                candidates.append((key, value))
    for key, value in candidates:
        label = classify_decision(value)
        if label is not None:
            return key, value, label
    return None, None, None


def extract_aspect_scores(reply: Dict[str, Any]) -> Tuple[Dict[str, float], Optional[float], Optional[float], Optional[float], Optional[str]]:
    content_map = extract_content_map(reply)
    numeric_scores: Dict[str, float] = {}
    overall_score = None
    score_min = None
    score_max = None
    score_key = None
    for key, text in content_map.items():
        value, minimum, maximum = extract_number_and_scale(text)
        if value is None:
            continue
        numeric_scores[key] = value
        if score_key is None and looks_like_score_key(key):
            overall_score = value
            score_min = minimum
            score_max = maximum
            score_key = key
    return numeric_scores, overall_score, score_min, score_max, score_key


def normalize_text_record(submission: Dict[str, Any]) -> Tuple[str, str, str]:
    content_map = extract_content_map(submission)
    title = content_map.get("title", "").strip()
    abstract = content_map.get("abstract", "").strip()
    extras: List[str] = []
    for key in TEXT_KEYS:
        norm_key = normalize_key(key)
        value = content_map.get(norm_key, "").strip()
        if value and value not in {title, abstract}:
            extras.append(value)
    combined_parts = [part for part in [title, abstract] + extras if part]
    combined_text = "\n\n".join(combined_parts).strip()
    return title, abstract, combined_text


def build_records_from_submissions(
    submissions: Iterable[Dict[str, Any]],
    venue: str,
    year: int,
    timeout: int,
    page_size: int,
) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for submission in submissions:
        replies = submission.get("details", {}).get("replies") or []
        if not replies and submission.get("forum"):
            try:
                forum_notes = fetch_forum_replies(str(submission["forum"]), timeout=timeout, page_size=page_size)
                replies = [note for note in forum_notes if note.get("id") != submission.get("id")]
            except Exception:
                replies = []
        title, abstract, paper_text = normalize_text_record(submission)
        if not paper_text:
            continue
        decision_key, decision_text, decision_label = gather_decision(submission, replies)
        if decision_label is None:
            continue
        review_overall_scores: List[float] = []
        review_score_mins: List[float] = []
        review_score_maxs: List[float] = []
        aspect_score_lists: Dict[str, List[float]] = defaultdict(list)
        review_score_keys: Counter[str] = Counter()
        review_count = 0
        for reply in replies:
            invitation = flatten_content_value(reply.get("invitation"))
            if not is_review_invitation(invitation):
                continue
            numeric_scores, overall_score, score_min, score_max, score_key = extract_aspect_scores(reply)
            if not numeric_scores:
                continue
            review_count += 1
            for key, value in numeric_scores.items():
                aspect_score_lists[key].append(value)
            if overall_score is not None:
                review_overall_scores.append(overall_score)
                if score_min is not None:
                    review_score_mins.append(score_min)
                if score_max is not None:
                    review_score_maxs.append(score_max)
                if score_key:
                    review_score_keys[score_key] += 1
        aspect_means = {f"aspect_{k}": float(np.mean(v)) for k, v in sorted(aspect_score_lists.items()) if v}
        overall_score = float(np.mean(review_overall_scores)) if review_overall_scores else None
        raw_score_min = float(min(review_score_mins)) if review_score_mins else None
        raw_score_max = float(max(review_score_maxs)) if review_score_maxs else None
        dominant_score_key = review_score_keys.most_common(1)[0][0] if review_score_keys else None
        record = {
            "source": "openreview",
            "venue": venue,
            "year": year,
            "paper_id": submission.get("id"),
            "forum": submission.get("forum"),
            "title": title,
            "abstract": abstract,
            "paper_text": paper_text,
            "full_text": None,
            "decision_text": decision_text,
            "decision_key": decision_key,
            "decision_label": int(decision_label),
            "overall_score_raw": overall_score,
            "overall_score_key": dominant_score_key,
            "raw_score_min": raw_score_min,
            "raw_score_max": raw_score_max,
            "review_count": review_count,
        }
        record.update(aspect_means)
        records.append(record)
    return records


def clip01(value: Optional[float]) -> Optional[float]:
    if value is None or pd.isna(value):
        return None
    return float(max(0.0, min(1.0, value)))


def add_normalized_scores(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["normalized_overall_score"] = np.nan
    grouped = df.groupby(["venue", "year"], dropna=False)
    for (venue, year), index in grouped.groups.items():
        subset = df.loc[index]
        score_series = pd.to_numeric(subset["overall_score_raw"], errors="coerce")
        if score_series.notna().sum() == 0:
            continue
        explicit_min = pd.to_numeric(subset["raw_score_min"], errors="coerce")
        explicit_max = pd.to_numeric(subset["raw_score_max"], errors="coerce")
        min_value = explicit_min.dropna().min() if explicit_min.notna().any() else score_series.min()
        max_value = explicit_max.dropna().max() if explicit_max.notna().any() else score_series.max()
        if pd.isna(min_value) or pd.isna(max_value) or max_value <= min_value:
            min_value = score_series.min()
            max_value = score_series.max()
        if pd.isna(min_value) or pd.isna(max_value) or max_value <= min_value:
            continue
        normalized = (score_series - min_value) / (max_value - min_value)
        df.loc[index, "normalized_overall_score"] = normalized.clip(0.0, 1.0)
    return df


def compute_threshold(scores: np.ndarray, labels: np.ndarray) -> Dict[str, Any]:
    unique_scores = np.unique(scores)
    if len(unique_scores) == 1:
        threshold = float(unique_scores[0])
        preds = (scores >= threshold).astype(int)
        accuracy = float((preds == labels).mean())
        return {
            "threshold": threshold,
            "training_accuracy": accuracy,
            "candidate_count": 1,
        }
    candidates: List[float] = []
    candidates.append(float(unique_scores[0] - 1e-9))
    candidates.extend(float((a + b) / 2.0) for a, b in zip(unique_scores[:-1], unique_scores[1:]))
    candidates.append(float(unique_scores[-1] + 1e-9))
    best_threshold = candidates[0]
    best_accuracy = -1.0
    best_balance = float("inf")
    for threshold in candidates:
        preds = (scores >= threshold).astype(int)
        accuracy = float((preds == labels).mean())
        balance = abs(float(preds.mean()) - float(labels.mean()))
        if accuracy > best_accuracy or (accuracy == best_accuracy and balance < best_balance):
            best_threshold = threshold
            best_accuracy = accuracy
            best_balance = balance
    return {
        "threshold": float(best_threshold),
        "training_accuracy": float(best_accuracy),
        "candidate_count": len(candidates),
    }


def build_schema_report(df: pd.DataFrame) -> Dict[str, Any]:
    aspect_columns = sorted([c for c in df.columns if c.startswith("aspect_")])
    return {
        "num_rows": int(len(df)),
        "columns": sorted(df.columns.tolist()),
        "text_fields": {
            "title_nonempty": int(df["title"].fillna("").astype(str).str.len().gt(0).sum()),
            "abstract_nonempty": int(df["abstract"].fillna("").astype(str).str.len().gt(0).sum()),
            "paper_text_nonempty": int(df["paper_text"].fillna("").astype(str).str.len().gt(0).sum()),
            "full_text_nonempty": int(df["full_text"].fillna("").astype(str).str.len().gt(0).sum()),
        },
        "decision_fields": {
            "decision_text_nonempty": int(df["decision_text"].fillna("").astype(str).str.len().gt(0).sum()),
            "decision_labels": {str(k): int(v) for k, v in df["decision_label"].value_counts(dropna=False).to_dict().items()},
        },
        "score_fields": {
            "overall_score_raw_nonnull": int(pd.to_numeric(df["overall_score_raw"], errors="coerce").notna().sum()),
            "normalized_overall_score_nonnull": int(pd.to_numeric(df["normalized_overall_score"], errors="coerce").notna().sum()),
            "overall_score_keys": {str(k): int(v) for k, v in df["overall_score_key"].fillna("missing").value_counts().to_dict().items()},
            "aspect_score_columns": aspect_columns,
        },
        "sources": {
            "source_counts": {str(k): int(v) for k, v in df["source"].value_counts().to_dict().items()},
            "venue_year_counts": {
                f"{venue}-{year}": int(count)
                for (venue, year), count in df.groupby(["venue", "year"]).size().to_dict().items()
            },
        },
    }


def save_split(df: pd.DataFrame, stem: str, out_dir: Path) -> Dict[str, str]:
    parquet_path = out_dir / f"{stem}.parquet"
    jsonl_path = out_dir / f"{stem}.jsonl"
    df.to_parquet(parquet_path, index=False)
    df.to_json(jsonl_path, orient="records", lines=True, force_ascii=False)
    return {"parquet": parquet_path.name, "jsonl": jsonl_path.name}


def maybe_build_research_seed(results: Dict[str, Any], metadata_path: str) -> Optional[Dict[str, Any]]:
    train_acc = results.get("threshold", {}).get("training_accuracy")
    scored_heldout = results.get("counts", {}).get("test_with_numeric_score", 0) + results.get("counts", {}).get("validation_with_numeric_score", 0)
    accept_rate_by_venue = results.get("accept_rate_by_venue", {})
    if train_acc is None or scored_heldout < 300:
        return None
    if train_acc < 0.62 and len(accept_rate_by_venue) >= 2:
        rates = list(accept_rate_by_venue.values())
        if max(rates) - min(rates) >= 0.25:
            return {
                "title": "Venue-dependent score scales weaken a single accept threshold",
                "summary": "A global normalized recommendation threshold had limited training accuracy while venue accept rates varied substantially, suggesting hidden calibration differences across venues or years.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "threshold_training_accuracy": train_acc,
                    "accept_rate_by_venue": accept_rate_by_venue,
                },
                "follow_up_questions": [
                    "Would venue-specific or year-specific thresholds recover much higher decision predictability?",
                    "Do aspect-score profiles explain disagreements near the decision boundary better than overall score alone?",
                ],
                "tags": ["peer-review", "calibration", "dataset-shift", "decision-boundary"],
                "confidence": 0.57,
                "evidence_paths": [metadata_path, "results.json"],
            }
    return None


def main() -> int:
    project_dir = Path(__file__).resolve().parent
    random.seed(SEED)
    np.random.seed(SEED)
    results: Dict[str, Any] = {
        "status": "started",
        "project_dir": str(project_dir),
    }
    try:
        config = load_config(project_dir)
        results["config"] = config
        all_records: List[Dict[str, Any]] = []
        fetch_errors: List[Dict[str, str]] = []
        max_examples = int(config["max_examples"])
        timeout = int(config["request_timeout_sec"])
        page_size = int(config["page_size"])

        for venue_spec in config["openreview_venues"]:
            venue = str(venue_spec["venue"])
            for year in venue_spec["years"]:
                if len(all_records) >= max_examples:
                    break
                try:
                    submissions = fetch_openreview_submissions(venue, int(year), timeout=timeout, page_size=page_size)
                    records = build_records_from_submissions(
                        submissions,
                        venue=venue,
                        year=int(year),
                        timeout=timeout,
                        page_size=page_size,
                    )
                    safe_print(f"[parse] venue={venue} year={year} usable_records={len(records)}")
                    all_records.extend(records)
                except urllib.error.HTTPError as exc:
                    fetch_errors.append({"venue": venue, "year": str(year), "error": f"HTTPError {exc.code}: {exc.reason}"})
                    safe_print(f"[warn] venue={venue} year={year} http error: {exc}")
                except urllib.error.URLError as exc:
                    fetch_errors.append({"venue": venue, "year": str(year), "error": f"URLError: {exc.reason}"})
                    safe_print(f"[warn] venue={venue} year={year} url error: {exc}")
                except Exception as exc:
                    fetch_errors.append({"venue": venue, "year": str(year), "error": f"{type(exc).__name__}: {exc}"})
                    safe_print(f"[warn] venue={venue} year={year} parse error: {exc}")
            if len(all_records) >= max_examples:
                break

        if not all_records:
            raise RuntimeError("No usable records were downloaded from OpenReview.")

        df = pd.DataFrame(all_records)
        df = df.drop_duplicates(subset=["paper_id"]).reset_index(drop=True)
        if len(df) > max_examples:
            df = df.sample(n=max_examples, random_state=SEED).reset_index(drop=True)
        df = add_normalized_scores(df)

        df["text_len"] = df["paper_text"].fillna("").astype(str).str.len()
        df = df[df["text_len"] > 0].reset_index(drop=True)
        if df.empty:
            raise RuntimeError("Downloaded records did not contain usable text fields.")

        stratify_labels = df["decision_label"] if df["decision_label"].nunique() > 1 else None
        train_df, temp_df = train_test_split(
            df,
            test_size=0.3,
            random_state=SEED,
            stratify=stratify_labels,
        )
        temp_stratify = temp_df["decision_label"] if temp_df["decision_label"].nunique() > 1 else None
        val_df, test_df = train_test_split(
            temp_df,
            test_size=0.5,
            random_state=SEED,
            stratify=temp_stratify,
        )
        train_df = train_df.reset_index(drop=True)
        val_df = val_df.reset_index(drop=True)
        test_df = test_df.reset_index(drop=True)

        train_scored = train_df[pd.to_numeric(train_df["normalized_overall_score"], errors="coerce").notna()].copy()
        if train_scored.empty:
            raise RuntimeError("No numeric score data were found in the training split.")

        threshold_info = compute_threshold(
            train_scored["normalized_overall_score"].to_numpy(dtype=float),
            train_scored["decision_label"].to_numpy(dtype=int),
        )
        threshold = float(threshold_info["threshold"])
        for split_df in [train_df, val_df, test_df]:
            split_df["score_threshold"] = threshold
            split_df["signed_margin"] = pd.to_numeric(split_df["normalized_overall_score"], errors="coerce") - threshold
            split_df["is_near_threshold"] = False

        heldout_scored = pd.concat([val_df.assign(split="validation"), test_df.assign(split="test")], ignore_index=True)
        heldout_scored = heldout_scored[pd.to_numeric(heldout_scored["signed_margin"], errors="coerce").notna()].copy()
        if heldout_scored.empty:
            near_threshold_df = heldout_scored.copy()
        else:
            heldout_scored["abs_margin"] = heldout_scored["signed_margin"].abs()
            fraction = float(config["near_threshold_fraction"])
            max_near = int(config["near_threshold_max_examples"])
            near_n = max(1, min(max_near, int(math.ceil(len(heldout_scored) * fraction))))
            near_threshold_df = heldout_scored.sort_values(["abs_margin", "paper_id"], ascending=[True, True]).head(near_n).copy()
            near_threshold_df["is_near_threshold"] = True
            val_ids = set(near_threshold_df[near_threshold_df["split"] == "validation"]["paper_id"].tolist())
            test_ids = set(near_threshold_df[near_threshold_df["split"] == "test"]["paper_id"].tolist())
            val_df.loc[val_df["paper_id"].isin(val_ids), "is_near_threshold"] = True
            test_df.loc[test_df["paper_id"].isin(test_ids), "is_near_threshold"] = True

        schema_report = build_schema_report(df)

        save_map = {
            "train": save_split(train_df, "train", project_dir),
            "validation": save_split(val_df, "validation", project_dir),
            "test": save_split(test_df, "test", project_dir),
            "near_threshold_eval": save_split(near_threshold_df, "near_threshold_eval", project_dir),
            "full_normalized": save_split(df, "normalized_all", project_dir),
        }
        schema_path = project_dir / "schema_report.json"
        write_json(schema_path, schema_report)

        threshold_metadata = {
            "source": "openreview",
            "threshold": threshold,
            "threshold_definition": config["threshold_definition"],
            "training_accuracy": threshold_info["training_accuracy"],
            "candidate_count": threshold_info["candidate_count"],
            "score_column": "normalized_overall_score",
            "label_column": "decision_label",
            "split_scope": "training",
            "notes": "Positive signed margins indicate scores above the learned accept threshold.",
        }
        threshold_metadata_path = project_dir / "threshold_metadata.json"
        write_json(threshold_metadata_path, threshold_metadata)

        counts = {
            "all_examples": int(len(df)),
            "train_examples": int(len(train_df)),
            "validation_examples": int(len(val_df)),
            "test_examples": int(len(test_df)),
            "near_threshold_examples": int(len(near_threshold_df)),
            "train_with_numeric_score": int(pd.to_numeric(train_df["normalized_overall_score"], errors="coerce").notna().sum()),
            "validation_with_numeric_score": int(pd.to_numeric(val_df["normalized_overall_score"], errors="coerce").notna().sum()),
            "test_with_numeric_score": int(pd.to_numeric(test_df["normalized_overall_score"], errors="coerce").notna().sum()),
        }
        accept_rate_by_venue = {
            str(k): float(v)
            for k, v in df.groupby("venue")["decision_label"].mean().round(4).to_dict().items()
        }

        results.update(
            {
                "status": "ok",
                "source_used": "openreview",
                "artifacts": save_map,
                "schema_report_path": schema_path.name,
                "threshold_metadata_path": threshold_metadata_path.name,
                "counts": counts,
                "threshold": threshold_metadata,
                "accept_rate_by_venue": accept_rate_by_venue,
                "fetch_errors": fetch_errors,
                "success_criteria": {
                    "min_train_examples_met": counts["train_examples"] >= int(config["min_train_examples"]),
                    "min_eval_examples_met": (counts["validation_examples"] + counts["test_examples"]) >= int(config["min_eval_examples"]),
                    "min_scored_heldout_examples_met": (counts["validation_with_numeric_score"] + counts["test_with_numeric_score"]) >= int(config["min_scored_heldout_examples"]),
                },
            }
        )

        research_seed = maybe_build_research_seed(results, threshold_metadata_path.name)
        if research_seed:
            write_json(project_dir / "research_seed.json", research_seed)
            results["research_seed"] = research_seed

        write_json(project_dir / "results.json", results)
        safe_print("[done] wrote results.json and normalized dataset artifacts")
        return 0
    except Exception as exc:
        results.update(
            {
                "status": "error",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        )
        write_json(project_dir / "results.json", results)
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())