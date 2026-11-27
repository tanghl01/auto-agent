"""Statistical tester — statistical tests for comparing machine learning methods."""

import logging
import math
from typing import Any

import numpy as np
from scipy import stats

logger = logging.getLogger(__name__)


class StatisticalTester:
    """Perform statistical tests for method comparisons.
    
    Supports:
    - Paired t-test
    - Wilcoxon signed-rank test
    - Friedman test
    - Nemenyi post-hoc test
    - Bayesian comparison
    - Effect size (Cohen's d, Cliff's delta)
    - Confidence intervals
    """

    def __init__(self, cfg: dict[str, Any] | None = None):
        self.cfg = cfg or {}
        self.alpha = self.cfg.get("alpha", 0.05)

    def is_available(self) -> bool:
        return True

    def paired_ttest(
        self,
        baseline: list[float],
        method: list[float],
    ) -> dict[str, Any]:
        """Paired t-test comparing baseline vs method."""
        if len(baseline) != len(method):
            return {"error": "Length mismatch between baseline and method"}
            
        diffs = np.array(method) - np.array(baseline)
        
        result = stats.ttest_rel(baseline, method)
        
        mean_diff = np.mean(diffs)
        std_diff = np.std(diffs, ddof=1)
        se = std_diff / math.sqrt(len(diffs))
        ci = stats.t.ppf(1 - self.alpha / 2, len(diffs) - 1) * se
        
        return {
            "test": "paired_ttest",
            "n": len(diffs),
            "t_statistic": float(result.statistic),
            "p_value": float(result.pvalue),
            "significant": result.pvalue < self.alpha,
            "mean_diff": float(mean_diff),
            "std_diff": float(std_diff),
            "ci_lower": float(mean_diff - ci),
            "ci_upper": float(mean_diff + ci),
        }

    def wilcoxon(
        self,
        baseline: list[float],
        method: list[float],
    ) -> dict[str, Any]:
        """Wilcoxon signed-rank test (non-parametric alternative)."""
        if len(baseline) != len(method):
            return {"error": "Length mismatch between baseline and method"}
            
        diffs = np.array(method) - np.array(baseline)
        diffs = diffs[diffs != 0]  # Remove zeros
        
        if len(diffs) < 5:
            return {"error": "Not enough non-zero differences"}
            
        result = stats.wilcoxon(diffs)
        
        return {
            "test": "wilcoxon",
            "n": len(diffs),
            "w_statistic": float(result.statistic),
            "p_value": float(result.pvalue),
            "significant": result.pvalue < self.alpha,
        }

    def friedman_test(
        self,
        datasets: list[dict[str, float]],
    ) -> dict[str, Any]:
        """Friedman test for multiple methods over multiple datasets."""
        if len(datasets) < 2:
            return {"error": "Need at least 2 datasets"}
            
        methods = list(datasets[0].keys())
        if len(methods) < 2:
            return {"error": "Need at least 2 methods"}
            
        data = np.array([[d.get(m, 0) for m in methods] for d in datasets])
        
        result = stats.friedmanchisquare(*data.T)
        
        return {
            "test": "friedman",
            "n_datasets": len(datasets),
            "n_methods": len(methods),
            "chi_square": float(result.statistic),
            "p_value": float(result.pvalue),
            "significant": result.pvalue < self.alpha,
        }

    def nemenyi(
        self,
        datasets: list[dict[str, float]],
        alpha: float | None = None,
    ) -> dict[str, float]:
        """Nemenyi post-hoc test after Friedman test."""
        alpha = alpha or self.alpha
        n_datasets = len(datasets)
        methods = list(datasets[0].keys())
        n_methods = len(methods)
        
        if n_datasets < 2 or n_methods < 2:
            return {"error": "Need at least 2 datasets and 2 methods"}
            
        ranks = []
        for d in datasets:
            sorted_items = sorted(d.items(), key=lambda x: x[1], reverse=True)
            rank = {m: 0.0 for m in methods}
            for i, (m, v) in enumerate(sorted_items):
                rank[m] = (i + 1)
            ranks.append(rank)
            
        avg_ranks = {m: np.mean([r[m] for r in ranks]) for m in methods}
        
        critical_diff = 2.728 * math.sqrt(n_methods * (n_methods + 1) / (6 * n_datasets))
        
        pairwise = {}
        for i, m1 in enumerate(methods):
            for m2 in methods[i + 1:]:
                diff = abs(avg_ranks[m1] - avg_ranks[m2])
                pairwise[f"{m1}_vs_{m2}"] = {
                    "diff": float(diff),
                    "significant": diff > critical_diff,
                    "critical_diff": float(critical_diff),
                }
                
        return {
            "test": "nemenyi",
            "avg_ranks": {k: float(v) for k, v in avg_ranks.items()},
            "critical_diff": float(critical_diff),
            "pairwise": pairwise,
        }

    def bayesian_comparison(
        self,
        baseline: list[float],
        method: list[float],
    ) -> dict[str, Any]:
        """Bayesian comparison using effect size estimation."""
        if len(baseline) != len(method):
            return {"error": "Length mismatch"}
            
        diffs = np.array(method) - np.array(baseline)
        
        mean_diff = np.mean(diffs)
        std_diff = np.std(diffs, ddof=1)
        n = len(diffs)
        
        se = std_diff / math.sqrt(n)
        ci_lower = mean_diff - 1.96 * se
        ci_upper = mean_diff + 1.96 * se
        
        prob_better = np.mean(diffs > 0)
        prob_worse = np.mean(diffs < 0)
        
        return {
            "test": "bayesian_comparison",
            "n": n,
            "mean_diff": float(mean_diff),
            "std_diff": float(std_diff),
            "ci_lower": float(ci_lower),
            "ci_upper": float(ci_upper),
            "prob_better": float(prob_better),
            "prob_worse": float(prob_worse),
            "effect_direction": "better" if mean_diff > 0 else "worse",
        }

    def cohens_d(
        self,
        baseline: list[float],
        method: list[float],
    ) -> dict[str, Any]:
        """Cohen's d effect size."""
        if len(baseline) != len(method):
            return {"error": "Length mismatch"}
            
        mean1 = np.mean(baseline)
        mean2 = np.mean(method)
        std1 = np.std(baseline, ddof=1)
        std2 = np.std(method, ddof=1)
        
        pooled_std = math.sqrt((std1**2 + std2**2) / 2)
        
        if pooled_std == 0:
            return {"error": "Zero variance"}
            
        d = (mean2 - mean1) / pooled_std
        
        interpretation = "negligible"
        if abs(d) >= 0.8:
            interpretation = "large"
        elif abs(d) >= 0.5:
            interpretation = "medium"
        elif abs(d) >= 0.2:
            interpretation = "small"
            
        return {
            "test": "cohens_d",
            "d": float(d),
            "interpretation": interpretation,
            "mean1": float(mean1),
            "mean2": float(mean2),
        }

    def cliffs_delta(
        self,
        baseline: list[float],
        method: list[float],
    ) -> dict[str, Any]:
        """Cliff's delta effect size (non-parametric)."""
        if len(baseline) != len(method):
            return {"error": "Length mismatch"}
            
        n1, n2 = len(baseline), len(method)
        dominance = 0
        
        for x in baseline:
            for y in method:
                if x < y:
                    dominance += 1
                elif x > y:
                    dominance -= 1
                    
        delta = dominance / (n1 * n2)
        
        interpretation = "negligible"
        if abs(delta) >= 0.474:
            interpretation = "large"
        elif abs(delta) >= 0.33:
            interpretation = "medium"
        elif abs(delta) >= 0.147:
            interpretation = "small"
            
        return {
            "test": "cliffs_delta",
            "delta": float(delta),
            "interpretation": interpretation,
        }

    def wins_loss_ties(
        self,
        baseline: list[float],
        method: list[float],
    ) -> dict[str, Any]:
        """Count wins, losses, ties."""
        if len(baseline) != len(method):
            return {"error": "Length mismatch"}
            
        wins = sum(m > b for b, m in zip(baseline, method))
        losses = sum(m < b for b, m in zip(baseline, method))
        ties = sum(m == b for b, m in zip(baseline, method))
        
        return {
            "test": "win_loss",
            "wins": wins,
            "losses": losses,
            "ties": ties,
            "win_rate": wins / len(baseline) if baseline else 0,
        }

    def run_all_tests(
        self,
        baseline: list[float],
        method: list[float],
    ) -> dict[str, Any]:
        """Run all available statistical tests."""
        results = {}
        
        if len(baseline) == len(method) and len(baseline) >= 5:
            results["paired_ttest"] = self.paired_ttest(baseline, method)
            results["wilcoxon"] = self.wilcoxon(baseline, method)
            results["bayesian"] = self.bayesian_comparison(baseline, method)
            results["cohens_d"] = self.cohens_d(baseline, method)
            results["cliffs_delta"] = self.cliffs_delta(baseline, method)
            results["win_loss"] = self.wins_loss_ties(baseline, method)
            
        return results


def format_pvalue(p: float) -> str:
    """Format p-value for display."""
    if p < 0.001:
        return "p < 0.001"
    elif p < 0.01:
        return f"p = {p:.3f}"
    else:
        return f"p = {p:.4f}"


def format_effect_size(d: float) -> str:
    """Format effect size with interpretation."""
    interpretation = "negligible"
    if abs(d) >= 0.8:
        interpretation = "large"
    elif abs(d) >= 0.5:
        interpretation = "medium"
    elif abs(d) >= 0.2:
        interpretation = "small"
    return f"d = {d:.3f} ({interpretation})"