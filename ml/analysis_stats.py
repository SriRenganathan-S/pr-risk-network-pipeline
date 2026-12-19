#!/usr/bin/env python3
"""Associational inference for the same eligible PR population."""

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from features import engineer_features, load_pr_features
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.statistics import logrank_test

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ml/results"
SEED = 42


def main():
    """Fit association and survival models and save statistical evidence."""
    OUT.mkdir(exist_ok=True)
    raw = load_pr_features()
    df, cols = engineer_features(raw)
    numeric = [
        "is_first_pr",
        "log_total_lines_changed",
        "log_changed_files",
        "is_draft",
        "author_prior_merge_rate",
        "is_weekend",
    ] + [c for c in cols if c.startswith("repo_")][:-1]
    fit = sm.GLM(
        df["merged_within_48h"],
        sm.add_constant(df[numeric], has_constant="add"),
        family=sm.families.Binomial(),
    ).fit()
    ci = fit.conf_int()
    odds = pd.DataFrame(
        {
            "term": fit.params.index,
            "odds_ratio": np.exp(fit.params.values),
            "ci_lower": np.exp(ci[0].values),
            "ci_upper": np.exp(ci[1].values),
            "p_value": fit.pvalues.values,
        }
    )
    odds.to_csv(OUT / "logit_odds_ratios.csv", index=False)
    latest = df[["created_at", "merged_at", "closed_at"]].max().max()
    end = df["merged_at"].fillna(df["closed_at"]).fillna(latest)
    duration = (end - df["created_at"]).dt.total_seconds() / 86400
    event = df["merged_at"].notna().astype(int)
    result = {"logit_n": len(df), "km_median_days_by_repo": {}, "logrank_p_value": None, "cox": {}}
    plt.figure()
    for repo, part in df.groupby("repo"):
        idx = part.index
        km = KaplanMeierFitter().fit(duration.loc[idx], event.loc[idx], label=repo)
        km.plot_survival_function()
        result["km_median_days_by_repo"][repo] = (
            None if not np.isfinite(km.median_survival_time_) else float(km.median_survival_time_)
        )
    plt.title("Kaplan-Meier time to merge by repository")
    plt.savefig(OUT / "km_by_repo.png", dpi=150, bbox_inches="tight")
    plt.close()
    first = df["is_first_pr"] == 1
    returning = ~first
    lr = logrank_test(
        duration[first],
        duration[returning],
        event_observed_A=event[first],
        event_observed_B=event[returning],
    )
    result["logrank_p_value"] = float(lr.p_value)
    plt.figure()
    for label, mask in [("first-time", first), ("returning", returning)]:
        KaplanMeierFitter().fit(duration[mask], event[mask], label=label).plot_survival_function()
    plt.title("Kaplan-Meier: first-time vs returning")
    plt.savefig(OUT / "km_first_time_vs_returning.png", dpi=150, bbox_inches="tight")
    plt.close()
    cox = pd.DataFrame(
        {
            "duration": duration,
            "event": event,
            "is_first_pr": df["is_first_pr"],
            "log_total_lines_changed": df["log_total_lines_changed"],
            "log_changed_files": df["log_changed_files"],
            "is_draft": df["is_draft"],
            "author_prior_merge_rate": df["author_prior_merge_rate"],
            "is_weekend": df["is_weekend"],
        }
    )
    cph = CoxPHFitter().fit(cox, "duration", "event")
    row = cph.summary.loc["is_first_pr"]
    result["cox"] = {
        "is_first_pr_hazard_ratio": float(np.exp(row["coef"])),
        "ci_lower": float(np.exp(row["coef lower 95%"])),
        "ci_upper": float(np.exp(row["coef upper 95%"])),
        "p_value": float(row["p"]),
    }
    result["limitation"] = (
        "Closed-unmerged and open PRs are censored; competing risks are not modeled."
    )
    (OUT / "stats_results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
