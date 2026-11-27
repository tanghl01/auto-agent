from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "artifacts"
OUT.mkdir(parents=True, exist_ok=True)

runs = pd.read_csv(ROOT / "exp/manual_independent_lora_audit_20260507/artifacts/runs.csv")
subset = runs[runs["rank"].isin([2, 64])].copy()
pivot = subset.pivot(index="seed", columns=["regime", "rank"], values="test_accuracy")

rows = []
for seed in pivot.index:
    inverse_gap = float(
        pivot.loc[seed, ("inverse_rank_original_steps", 64)]
        - pivot.loc[seed, ("inverse_rank_original_steps", 2)]
    )
    equal_gap = float(pivot.loc[seed, ("equal_42_steps", 64)] - pivot.loc[seed, ("equal_42_steps", 2)])
    rows.append(
        {
            "seed": int(seed),
            "inverse_rank64_minus_rank2": inverse_gap,
            "equal42_rank64_minus_rank2": equal_gap,
            "budget_interaction": equal_gap - inverse_gap,
        }
    )

interaction = pd.DataFrame(rows)
vals = interaction["budget_interaction"].to_numpy()
mean = float(vals.mean())
std = float(vals.std(ddof=1))
se = float(std / np.sqrt(len(vals)))
t_975_df2 = 4.302652729911275
summary = {
    "n_seeds": int(len(vals)),
    "mean_inverse_rank64_minus_rank2": float(interaction["inverse_rank64_minus_rank2"].mean()),
    "mean_equal42_rank64_minus_rank2": float(interaction["equal42_rank64_minus_rank2"].mean()),
    "mean_budget_interaction": mean,
    "interaction_std": std,
    "interaction_t_ci_low": mean - t_975_df2 * se,
    "interaction_t_ci_high": mean + t_975_df2 * se,
    "positive_interaction_count": int((vals > 0).sum()),
}

interaction.to_csv(OUT / "rank64_rank2_seed_interaction.csv", index=False)
(OUT / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
print(interaction.to_string(index=False))
print(json.dumps(summary, indent=2, sort_keys=True))
