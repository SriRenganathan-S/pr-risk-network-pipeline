#!/usr/bin/env python3
"""Time-based model comparison with leakage evidence and robustness checks."""

import json
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from features import engineer_features, get_engine, load_pr_features, time_split
from sklearn.calibration import calibration_curve
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "ml/results"
MODELS = ROOT / "ml/models"
SEED = 42
GB_GRID = {"n_estimators": [100, 200], "max_depth": [2, 3], "learning_rate": [0.05, 0.1]}


def metrics_for(model, X, y):
    """Calculate classification and probability metrics for model on X and y."""
    pred = model.predict(X)
    proba = model.predict_proba(X)[:, 1]
    return {
        "accuracy": float(accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, proba)),
        "pr_auc": float(average_precision_score(y, proba)),
        "brier_score": float(brier_score_loss(y, proba)),
        "confusion_matrix": confusion_matrix(y, pred).tolist(),
    }


def bootstrap_ci(model, X, y, n=1000):
    """Estimate seeded percentile confidence intervals for accuracy and ROC-AUC."""
    rng = np.random.default_rng(SEED)
    y = np.asarray(y)
    X = X.reset_index(drop=True)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        if len(np.unique(y[idx])) < 2:
            continue
        vals.append(
            (
                accuracy_score(y[idx], model.predict(X.iloc[idx])),
                roc_auc_score(y[idx], model.predict_proba(X.iloc[idx])[:, 1]),
            )
        )
    vals = np.asarray(vals)
    return {
        "accuracy": [float(x) for x in np.percentile(vals[:, 0], [2.5, 97.5])],
        "roc_auc": [float(x) for x in np.percentile(vals[:, 1], [2.5, 97.5])],
    }


def tune_gb(X, y):
    """Tune Gradient Boosting on X and y with chronological cross-validation."""
    return GridSearchCV(
        GradientBoostingClassifier(random_state=SEED),
        GB_GRID,
        cv=TimeSeriesSplit(n_splits=5),
        scoring="roc_auc",
        n_jobs=-1,
    ).fit(X, y)


def write_data_summary():
    """Count key warehouse tables and write the data summary JSON artifact."""
    tables = [
        "raw_pull_requests",
        "raw_commits",
        "raw_reviews",
        "raw_issues",
        "raw_pr_details",
        "stg_pull_requests",
        "stg_reviews",
        "fact_pull_requests",
        "fact_commits",
        "dim_contributor",
        "dim_repo",
        "dim_date",
    ]
    engine = get_engine()
    counts = {}
    for table in tables:
        counts[table] = int(pd.read_sql(f"select count(*) as n from {table}", engine).iloc[0, 0])
    (RESULTS / "data_summary.json").write_text(
        json.dumps({"tables": counts}, indent=2), encoding="utf-8"
    )


def main():
    """Train, evaluate, and persist all requested PR risk model evidence."""
    RESULTS.mkdir(exist_ok=True)
    MODELS.mkdir(exist_ok=True)
    raw = load_pr_features()
    df, feature_cols = engineer_features(raw)
    train, test = time_split(df)
    X_train, y_train = train[feature_cols], train["merged_within_48h"]
    X_test, y_test = test[feature_cols], test["merged_within_48h"]
    print(f"Excluded open PRs: {len(raw)-len(df)}")
    print(f"Train: {len(train)} ({train.created_at.min()} to {train.created_at.max()})")
    print(f"Test: {len(test)} ({test.created_at.min()} to {test.created_at.max()})")
    clean_grid = tune_gb(X_train, y_train)
    gb = clean_grid.best_estimator_
    history_cols = {"author_prior_pr_count_in_repo", "author_prior_merge_rate", "is_first_pr"}
    no_history_cols = [c for c in feature_cols if c not in history_cols]
    no_history_grid = tune_gb(train[no_history_cols], y_train)
    gb_no_history = no_history_grid.best_estimator_
    leaky_cols = feature_cols + [
        c for c in ["comments", "review_comments", "commits_count"] if c in df
    ]
    leaky_grid = tune_gb(train[leaky_cols].fillna(0), y_train)
    leaky = leaky_grid.best_estimator_
    logit = Pipeline(
        [
            ("scale", StandardScaler()),
            ("model", LogisticRegression(max_iter=2000, random_state=SEED)),
        ]
    ).fit(X_train, y_train)
    majority = type(
        "Majority",
        (),
        {
            "predict": lambda s, X: np.zeros(len(X), dtype=int),
            "predict_proba": lambda s, X: np.tile([1.0, 0.0], (len(X), 1)),
        },
    )()
    models = {
        "majority_baseline": (majority, X_test),
        "logistic_regression": (logit, X_test),
        "gradient_boosting": (gb, X_test),
        "leaky_comparison": (leaky, test[leaky_cols].fillna(0)),
        "gb_without_author_history": (gb_no_history, test[no_history_cols]),
    }
    out = {
        "seed": SEED,
        "target": "merged_within_48h",
        "n_prs_used": len(df),
        "excluded_open_prs": len(raw) - len(df),
        "train_size": len(train),
        "test_size": len(test),
        "train_date_range": [str(train.created_at.min()), str(train.created_at.max())],
        "test_date_range": [str(test.created_at.min()), str(test.created_at.max())],
        "class_balance": {
            str(k): float(v)
            for k, v in df.merged_within_48h.value_counts(normalize=True).sort_index().items()
        },
        "feature_cols": feature_cols,
        "test_pr_counts_by_repo": {repo: len(part) for repo, part in test.groupby("repo")},
        "models": {},
    }
    for name, (model, X) in models.items():
        out["models"][name] = metrics_for(model, X, y_test)
    out["models"]["logistic_regression"]["bootstrap_ci_95"] = bootstrap_ci(logit, X_test, y_test)
    out["models"]["gradient_boosting"]["bootstrap_ci_95"] = bootstrap_ci(gb, X_test, y_test)
    out["best_params"] = {
        "gradient_boosting": clean_grid.best_params_,
        "gb_without_author_history": no_history_grid.best_params_,
        "leaky_comparison": leaky_grid.best_params_,
    }
    out["per_repo_metrics"] = {
        repo: {
            "test_count": len(part),
            **metrics_for(gb, part[feature_cols], part["merged_within_48h"]),
        }
        for repo, part in test.groupby("repo")
    }
    out["author_history_feature_cols"] = sorted(history_cols)
    out["gb_without_author_history_feature_cols"] = no_history_cols
    joblib.dump(
        {"model": gb, "feature_cols": feature_cols, "target": "merged_within_48h"},
        MODELS / "pr_risk_model.joblib",
    )
    (RESULTS / "metrics.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    write_data_summary()
    proba = gb.predict_proba(X_test)[:, 1]
    pred = gb.predict(X_test)
    fpr, tpr, _ = roc_curve(y_test, proba)
    plt.figure()
    plt.plot(fpr, tpr)
    plt.plot([0, 1], [0, 1], "--")
    plt.title("ROC curve")
    plt.savefig(RESULTS / "roc_curve.png", dpi=150, bbox_inches="tight")
    plt.close()
    precision, recall, _ = precision_recall_curve(y_test, proba)
    plt.figure()
    plt.plot(recall, precision)
    plt.title("Precision-recall curve")
    plt.savefig(RESULTS / "pr_curve.png", dpi=150, bbox_inches="tight")
    plt.close()
    plt.figure()
    plt.imshow(confusion_matrix(y_test, pred), cmap="Blues")
    plt.colorbar()
    plt.title("Confusion matrix")
    plt.savefig(RESULTS / "confusion_matrix.png", dpi=150, bbox_inches="tight")
    plt.close()
    frac, mean = calibration_curve(y_test, proba, n_bins=10)
    plt.figure()
    plt.plot(mean, frac, "o-")
    plt.plot([0, 1], [0, 1], "--")
    plt.title("Calibration curve")
    plt.savefig(RESULTS / "calibration_curve.png", dpi=150, bbox_inches="tight")
    plt.close()
    perm = permutation_importance(
        gb, X_test, y_test, scoring="roc_auc", n_repeats=10, random_state=SEED, n_jobs=-1
    )
    imp = pd.DataFrame(
        {
            "feature": feature_cols,
            "importance_mean": perm.importances_mean,
            "importance_std": perm.importances_std,
        }
    ).sort_values("importance_mean", ascending=False)
    imp.to_csv(RESULTS / "permutation_importance.csv", index=False)
    plt.figure(figsize=(8, 5))
    top = imp.head(15).sort_values("importance_mean")
    plt.barh(top.feature, top.importance_mean)
    plt.title("Permutation importance (test set)")
    plt.savefig(RESULTS / "permutation_importance.png", dpi=150, bbox_inches="tight")
    plt.close()
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
