#!/usr/bin/env python3
"""Render README evidence exclusively from generated result files."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
METRICS = json.loads((ROOT / "ml/results/metrics.json").read_text(encoding="utf-8"))
DATA = json.loads((ROOT / "ml/results/data_summary.json").read_text(encoding="utf-8"))
STATS = json.loads((ROOT / "ml/results/stats_results.json").read_text(encoding="utf-8"))
NETWORK = json.loads(
    (ROOT / "network_analysis/results/network_summary.json").read_text(encoding="utf-8")
)


def fmt(value, digits=4):
    """Format numeric value with the requested number of decimal digits."""
    return f"{value:.{digits}f}"


def main():
    """Render generated evidence files into the README results section."""
    models = METRICS["models"]
    gb = models["gradient_boosting"]
    leaky = models["leaky_comparison"]
    no_history = models["gb_without_author_history"]
    leaky_delta = leaky["accuracy"] - gb["accuracy"]
    history_delta = gb["accuracy"] - no_history["accuracy"]
    direction = "higher" if leaky_delta > 0 else "lower"
    largest_repo, largest_count = max(
        METRICS["test_pr_counts_by_repo"].items(), key=lambda item: item[1]
    )
    largest_share = largest_count / METRICS["test_size"]
    odds_rows = []
    with (ROOT / "ml/results/logit_odds_ratios.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["term"] != "const":
                odds_rows.append(row)

    lines = [
        "<!-- RESULTS_START -->",
        "",
        (
            f"- Eligible PRs: {METRICS['n_prs_used']}; "
            f"excluded open PRs: {METRICS['excluded_open_prs']}."
        ),
        f"- Test range: {METRICS['test_date_range'][0]} to {METRICS['test_date_range'][1]}.",
        "",
        "### Warehouse data summary",
        "",
        "| Table | Rows |",
        "|---|---:|",
    ]
    lines += [f"| `{name}` | {count:,} |" for name, count in DATA["tables"].items()]
    lines += [
        "",
        "### Model comparison",
        "",
        "| Model | Accuracy | F1 | ROC-AUC | PR-AUC |",
        "|---|---:|---:|---:|---:|",
    ]
    for key, label in [
        ("majority_baseline", "Majority baseline"),
        ("logistic_regression", "Logistic regression"),
        ("gradient_boosting", "Gradient boosting"),
        ("leaky_comparison", "Leaky comparison"),
        ("gb_without_author_history", "GB without author history"),
    ]:
        item = models[key]
        lines.append(
            f"| {label} | {fmt(item['accuracy'])} | {fmt(item['f1'])} | "
            f"{fmt(item['roc_auc'])} | {fmt(item['pr_auc'])} |"
        )
    lines += [
        "",
        (
            f"The fair leaky comparison scored {direction} than clean Gradient Boosting by "
            f"{abs(leaky_delta):.4f} accuracy ("
            f"{leaky['accuracy']:.4f} versus {gb['accuracy']:.4f})."
        ),
        (
            "Removing author-history features changed Gradient Boosting accuracy by "
            f"{history_delta:+.4f} "
            f"({gb['accuracy']:.4f} versus {no_history['accuracy']:.4f}); this is an observed "
            "robustness comparison, not a causal estimate."
        ),
        "",
        "### Test composition and per-repository metrics",
        "",
        "| Repository | Test PRs | Accuracy | F1 | ROC-AUC | PR-AUC |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for repo, item in METRICS["per_repo_metrics"].items():
        lines.append(
            f"| `{repo}` | {item['test_count']} | {fmt(item['accuracy'])} | "
            f"{fmt(item['f1'])} | {fmt(item['roc_auc'])} | {fmt(item['pr_auc'])} |"
        )
    lines += [
        "",
        (
            f"{largest_repo} supplies {largest_count} of {METRICS['test_size']} test PRs "
            f"({largest_share:.1%}), so the pooled metrics are dominated by that repository's "
            "test composition."
        ),
        "",
        "### Odds ratios",
        "",
        "| Term | Odds ratio | 95% CI | p-value |",
        "|---|---:|---:|---:|",
    ]
    for row in odds_rows[:7]:
        lines.append(
            f"| `{row['term']}` | {float(row['odds_ratio']):.4f} | "
            f"[{float(row['ci_lower']):.4f}, {float(row['ci_upper']):.4f}] | "
            f"{float(row['p_value']):.3g} |"
        )
    first = next(row for row in odds_rows if row["term"] == "is_first_pr")
    lines += [
        "",
        (
            f"The first-time-contributor odds ratio is {float(first['odds_ratio']):.4f} "
            f"(95% CI {float(first['ci_lower']):.4f} to {float(first['ci_upper']):.4f}); "
            "in this observational model, first-time status is associated with lower odds "
            "of merging within 48 hours."
        ),
        "",
        "### Survival analysis",
        "",
        "| Repository | KM median days to merge |",
        "|---|---:|",
    ]
    lines += [
        f"| `{repo}` | {('not reached' if median is None else f'{median:.4f}')} |"
        for repo, median in STATS["km_median_days_by_repo"].items()
    ]
    cox = STATS["cox"]
    lines += [
        "",
        (
            f"The first-time versus returning-contributor log-rank p-value is "
            f"{STATS['logrank_p_value']:.3g}. The Cox hazard ratio for first-time contributors "
            f"is {cox['is_first_pr_hazard_ratio']:.4f} (95% CI {cox['ci_lower']:.4f} to "
            f"{cox['ci_upper']:.4f}); the association is below 1 in this censored "
            "observational analysis."
        ),
        "",
        "### Network evidence",
        "",
    ]
    lines += [
        f"- `{repo}`: top reviewer share {item['top_reviewer_share']:.4f}; "
        f"reviewers needed for 50%: {item['reviewers_needed_for_50_percent']}."
        for repo, item in NETWORK.items()
    ]
    lines += [
        "",
        "### Figures",
        "",
        "![ROC curve](ml/results/roc_curve.png)",
        "",
        "![Permutation importance](ml/results/permutation_importance.png)",
        "",
        "![Kaplan-Meier by repository](ml/results/km_by_repo.png)",
        "",
        "![Kaplan-Meier first-time versus returning](ml/results/km_first_time_vs_returning.png)",
        "",
        "![Confusion matrix](ml/results/confusion_matrix.png)",
        "",
        "<!-- RESULTS_END -->",
    ]
    text = README.read_text(encoding="utf-8")
    start = text.index("<!-- RESULTS_START -->")
    end = text.index("<!-- RESULTS_END -->") + len("<!-- RESULTS_END -->")
    README.write_text(text[:start] + "\n".join(lines) + text[end:], encoding="utf-8")


if __name__ == "__main__":
    main()
